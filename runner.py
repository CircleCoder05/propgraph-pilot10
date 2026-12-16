"""Common sandbox, transport, accounting and grading for the evolution agent."""
import json
import os
import platform
import shlex
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import benchmark_runtime as runtime
from workspace import Workspace


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')


def round_budget_stream(stream, deadline, budget_error):
    """Stop accepting stream chunks once the per-round wall budget expires."""
    try:
        for chunk in stream:
            if time.monotonic() >= deadline:
                raise budget_error()
            yield chunk
    finally:
        close = getattr(stream, 'close', None)
        if close:
            close()


def malformed_native_arguments(response):
    """Describe syntactically broken tool arguments without retaining their contents."""
    issues = []
    for choice in response.choices:
        for index, call in enumerate(choice.message.tool_calls or ()):
            if call.function.name not in {'bash', 'ioi'}:
                continue
            try:
                json.loads(call.function.arguments)
            except (TypeError, UnicodeError, ValueError):
                issues.append({'choice': choice.index, 'call': index, 'tool': call.function.name})
    return issues


def ordinary_task(code, round_id, chain, include_history=True):
    order = chain['delivered'] + chain['active']
    history = order[:order.index(round_id)] if include_history else []
    prior = '\n\n'.join(f'### Requirement {rid}\n\n{runtime.req_text(code, rid)}' for rid in history)
    prefix = ('Earlier ordinary requirements follow in chronological order. '
              'The repository contains the previous submitted patches. Verify their behavior as needed.\n\n'
              + prior + '\n\n') if prior else ''
    issue = runtime.req_text(code, round_id)
    return prefix + f'## Current requirement ({round_id})\n\n' + issue + '\n', issue


def round_agent(group, chain, run, app, key, round_id, issue, text, memory):
    import yaml
    from minisweagent.environments.local import LocalEnvironment, _run
    from minisweagent.exceptions import LimitsExceeded, TimeExceeded
    from agent_controller.agent import EvolutionAgent
    from agent_controller.model import ControllerModel
    from stream_transport import assemble_stream

    config = yaml.safe_load((runtime.SRC / 'framework/src/minisweagent/config/mini.yaml').read_text())
    started = time.monotonic()
    stop = started + group['seconds']
    stats = dict(requests=0, tokens=0, retries=0, failed=0, malformed_responses=0,
                 malformed_retries=0, model_seconds=0.0,
                 failed_model_seconds=0.0, retry_wait_seconds=0.0, shell_seconds=0.0)

    def redact(text):
        return text.replace(key, '[REDACTED]') if key else text

    def budget_exit(kind, label):
        return kind({'role': 'exit', 'content': label, 'extra': {'exit_status': label, 'submission': ''}})

    class Model(ControllerModel):
        def _request(self, messages, remaining, **kwargs):
            stream = super()._query(messages, timeout=min(300, remaining), stream=True,
                                    stream_options={'include_usage': True}, **kwargs)
            bounded = round_budget_stream(stream, stop, lambda: budget_exit(TimeExceeded, 'TimeExceeded'))
            response = assemble_stream(bounded, messages, run / f"stream-{stats['requests']}.jsonl", key)
            if time.monotonic() >= stop:
                raise budget_exit(TimeExceeded, 'TimeExceeded')
            return response

        def _query(self, messages, **kwargs):
            attempt = 0
            malformed_retries = 0
            while True:
                remaining = stop - time.monotonic()
                if remaining <= 1:
                    raise budget_exit(TimeExceeded, 'TimeExceeded')
                if stats['requests'] >= group['requests']:
                    raise budget_exit(LimitsExceeded, 'LimitsExceeded')
                stats['requests'] += 1
                request_started = time.monotonic()
                try:
                    response = self._request(messages, remaining, **kwargs)
                except TimeExceeded:
                    stats['model_seconds'] += time.monotonic() - request_started
                    raise
                except Exception as error:
                    elapsed = time.monotonic() - request_started
                    stats['model_seconds'] += elapsed
                    stats['failed_model_seconds'] += elapsed
                    stats['failed'] += 1
                    status = getattr(error, 'status_code', None)
                    kind = type(error).__name__
                    with (run / 'transport-errors.jsonl').open('a') as log:
                        log.write(json.dumps({'request': stats['requests'], 'type': kind, 'status': status,
                                              'elapsed_seconds': round(elapsed, 3),
                                              'detail': redact(str(error))[:300]}) + '\n')
                    transient = status in {408, 429, 500, 502, 503, 504, 522, 524} or (
                        status is None and kind in {'Timeout', 'TimeoutError', 'APIConnectionError',
                                                    'ConnectionError', 'ServiceUnavailableError', 'RateLimitError'})
                    if not transient or attempt >= 5:
                        raise RuntimeError(f'Provider failure: {kind} ({status})') from None
                    attempt += 1
                    stats['retries'] += 1
                    wait_started = time.monotonic()
                    time.sleep(max(0, min(2 ** attempt, stop - wait_started)))
                    stats['retry_wait_seconds'] += time.monotonic() - wait_started
                    continue
                stats['model_seconds'] += time.monotonic() - request_started
                usage = getattr(response, 'usage', None)
                stats['tokens'] += getattr(usage, 'total_tokens', 0) or 0
                malformed = malformed_native_arguments(response)
                if malformed:
                    retry = (malformed_retries < 2 and stats['requests'] < group['requests']
                             and stop - time.monotonic() > 1)
                    stats['malformed_responses'] += 1
                    with (run / 'malformed-responses.jsonl').open('a') as log:
                        log.write(json.dumps({'request': stats['requests'], 'calls': malformed,
                                              'retried': retry}) + '\n')
                    if retry:
                        malformed_retries += 1
                        stats['malformed_retries'] += 1
                        continue
                return response

    def shell(cmd):
        remaining = stop - time.monotonic()
        if remaining <= 0:
            raise budget_exit(TimeExceeded, 'TimeExceeded')
        child_env = {k: v for k, v in os.environ.items() if k != 'OPENAI_API_KEY'}
        invocation = shlex.join(runtime.sandbox_cmd(chain, app, cmd))
        shell_started = time.monotonic()
        try:
            result = _run(invocation, str(run), child_env, min(300, remaining))
            return {'output': redact(result.stdout), 'returncode': result.returncode, 'exception_info': ''}
        except Exception as error:
            excerpt = getattr(error, 'output', '') or ''
            if isinstance(excerpt, bytes):
                excerpt = excerpt.decode(errors='replace')
            return {'output': redact(excerpt), 'returncode': -1, 'exception_info': type(error).__name__}
        finally:
            stats['shell_seconds'] += time.monotonic() - shell_started

    class Sandbox(LocalEnvironment):
        def execute(self, action, **kwargs):
            result = shell(action['command'])
            self._check_finished(result)
            return result

        def get_template_vars(self, **kwargs):
            return {**platform.uname()._asdict(), 'cwd': '/app', **kwargs}

    workspace = Workspace(app, run / 'private-index', shell)
    model_config = dict(config['model'])
    kwargs = dict(model_config.get('model_kwargs') or {})
    kwargs.update(api_base=runtime.API, max_tokens=16384, num_retries=0, parallel_tool_calls=False,
                  temperature=0, tool_choice='required')
    model_config.update(model_kwargs=kwargs, model_name='openai/' + group['model'], cost_tracking='ignore_errors')
    args = dict(config['agent'])
    args.update(step_limit=group['requests'], cost_limit=0, wall_time_limit_seconds=group['seconds'],
                output_path=run / 'trajectory.json')
    policy = 'HIST' if group['condition'] in {'CUR', 'E'} else group['condition']
    agent = EvolutionAgent(Model(with_controller=policy != 'HIST', **model_config),
                           Sandbox(), workspace=workspace, policy=policy,
                           round_id=round_id, issue=issue, memory=memory, log=run / 'agent-events.jsonl',
                           redact=redact, **args)
    try:
        outcome = agent.run('Implement this requirement in /app. The ordinary issue is also in '
                            '/task/TASK.md. Read /task/ENVIRONMENT.md for development instructions.\n\n' + text)
    except Exception as error:
        outcome = {'exit_status': type(error).__name__, 'detail': redact(str(error))[:300]}
    patch = workspace.patch()
    if key.encode() in patch:
        raise RuntimeError('credential detected in patch')
    state = agent.export_state()
    if state and key in json.dumps(state):
        raise RuntimeError('credential detected in agent state')
    return (patch, state, {'outcome': {k: v for k, v in outcome.items() if k != 'submission'},
                           'stats': stats, 'wall_seconds': round(time.monotonic() - started, 1)})


def read_plan(exp):
    return json.loads((runtime.SRC / 'chains/local/experiments' / (exp + '.json')).read_text())


def group_prefix(group, active):
    rounds = group['rounds']
    if not rounds or group.get('start_patches'):
        raise ValueError('the group must declare active rounds and no start_patches')
    first = active.index(rounds[0])
    if rounds != active[first:first + len(rounds)]:
        raise ValueError('group rounds must be a consecutive slice of active rounds')
    checkpoint = group.get('checkpoint')
    if checkpoint is None:
        if rounds != active:
            raise ValueError('a partial group must declare a checkpoint')
        return [], None
    if not first or group['condition'] not in {'GRAPH', 'FLAT'}:
        raise ValueError('a checkpoint requires a nonempty preceding controller run')
    if not checkpoint or Path(checkpoint).name != checkpoint or checkpoint == '..':
        raise ValueError('checkpoint must name a directory under checkpoints')
    parent = runtime.SRC / 'checkpoints' / checkpoint
    patches = [parent / rid / 'submission.patch' for rid in active[:first]]
    if missing := [patch for patch in patches if not patch.is_file()]:
        raise ValueError(f'missing checkpoint patches: {missing}')
    memory = json.loads(patches[-1].with_name('agent-state.json').read_text(encoding='utf-8'))
    return patches, memory


def run_group(exp, gid, key):
    group = next(row for row in read_plan(exp)['groups'] if row['id'] == gid)
    code = group['chain']
    chain = runtime.chain(code)
    patches, memory = group_prefix(group, chain['active'])
    root = runtime.OUT / exp / gid
    root.mkdir(parents=True, exist_ok=False)
    empty = root / 'empty-global-config'
    empty.mkdir()
    os.environ.update(OPENAI_API_KEY=key, MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT='1',
                      MSWEA_SILENT_STARTUP='1', LITELLM_LOCAL_MODEL_COST_MAP='True',
                      MSWEA_GLOBAL_CONFIG_DIR=str(empty))
    env_text = (runtime.SRC / 'chains/src/ENVIRONMENT.md').read_text()
    for rid in group['rounds']:
        run = root / rid
        run.mkdir()
        text, issue = ordinary_task(code, rid, chain, include_history=group['condition'] != 'CUR')
        if group['condition'] == 'E':
            explicit = runtime.CH / code / 'explicit' / (rid + '.md')
            if explicit.is_file():
                text += '\n' + explicit.read_text(encoding='utf8').strip() + '\n'
        (run / 'TASK.md').write_text(text, encoding='utf-8')
        jail = run / 'jail-app'
        try:
            app = runtime.make_app(code, patches, run / 'app')
            task = app.parent / 'task'
            task.mkdir()
            (task / 'TASK.md').write_text(text, encoding='utf-8')
            (task / 'ENVIRONMENT.md').write_text(env_text, encoding='utf-8')
            patch, state, execution = round_agent(group, chain, run, app, key, rid, issue, text, memory)
            if state is not None:
                memory = state
                write_json(run / 'agent-state.json', memory)
            path = run / 'submission.patch'
            path.write_bytes(patch)
            execution.update(group=gid, round=rid, condition=group['condition'], patch_bytes=len(patch))
            write_json(run / 'execution.json', execution)
            patches.append(path)
        finally:
            shutil.rmtree(jail, ignore_errors=True)
            shutil.rmtree(run / 'private-index', ignore_errors=True)
        try:
            res = runtime.evaluate(code, patches, run / 'eval')
            active = set(chain['active'][:chain['active'].index(rid)+1]) | set(chain['delivered'])
            obligations = {name: status for name, status in runtime.obligations(res).items()
                           if name.split('_')[0] in active}
            write_json(run / 'evaluation.json', {'cases': res, 'obligations': obligations})
            print(rid, execution['outcome'].get('exit_status'), len(obligations), flush=True)
        finally:
            shutil.rmtree(run / 'eval/jail-evalapp', ignore_errors=True)


def batch(exp, key):
    import subprocess

    plan = read_plan(exp)
    root = runtime.OUT / exp
    root.mkdir(parents=True, exist_ok=True)

    def execute(group):
        gid = group['id']
        with (root / (gid + '.log')).open('xb') as log:
            process = subprocess.run([sys.executable, __file__, 'run', exp, gid], input=(key + '\n').encode(),
                                     stdout=log, stderr=subprocess.STDOUT)
        return {'group': gid, 'rc': process.returncode, 't': time.time()}

    from concurrent.futures import as_completed
    with ThreadPoolExecutor(max_workers=plan['max_parallel']) as executor:
        futures = [executor.submit(execute, g) for g in plan['groups']]
        for future in as_completed(futures):
            result = future.result()
            with (root / 'batch-state.jsonl').open('a') as log:
                log.write(json.dumps(result) + '\n')
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    mode, experiment, *rest = sys.argv[1:]
    key = sys.stdin.readline().strip()
    if not key:
        raise SystemExit('Model credential required on stdin')
    if mode == 'batch':
        batch(experiment, key)
    elif mode == 'run':
        run_group(experiment, rest[0], key)
    else:
        raise SystemExit('unsupported runner mode')
