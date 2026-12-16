"""Integrate the GRAPH-v4 IOI policy with mini-swe-agent's tool loop (drop-in compatible with v3 runner)."""
import json
import time

from minisweagent.agents.default import DefaultAgent
from minisweagent.exceptions import Submitted

from .policy import GRAPH_V4_IMPACT_INSTRUCTIONS, INSTRUCTIONS, IOIController


def observation(output, returncode=0):
    return {'output': output, 'returncode': returncode, 'exception_info': ''}


def seed_observation(result):
    required = result['required_old_reviews']
    advisory = result.get('advisory_old_reviews', {})
    summary = {
        'required_review_ids': list(required),
        'advisory_review_ids': list(advisory),
        'required_old_reviews': {oid: item['record']['behavior'][:200] for oid, item in required.items()},
        'advisory_old_reviews': {
            oid: {'behavior': item['record']['behavior'][:180], 'reasons': item['reasons']}
            for oid, item in advisory.items()
        },
        'new_clauses': {oid: {k: cl[k] for k in ('text', 'quote')} for oid, cl in result['new_clauses'].items()},
        'historical_premise_ids': list(result['historical_premises_to_consider']),
        'source_candidates': result['source_candidates'],
        'context': result['context'],
    }
    if cands := result.get('caller_candidates'):
        summary['caller_candidates'] = cands
    return summary


def plan_observation(result):
    return result


def diff_observation(result):
    pending = result.get('pending')
    if not isinstance(pending, dict):
        return result
    summary = {
        'snapshot': result['snapshot'],
        'changed_paths': result['changed_paths'],
        'changed_scopes': result.get('changed_scopes', []),
        'pending_ids': list(pending),
        'pending': {oid: rec['behavior'][:200] for oid, rec in pending.items()},
        'auto_replayed_count': len(result.get('auto_replayed', {})),
        'failed_replays': result.get('failed_replays', []),
    }
    if triggers := result.get('graph_triggers'):
        summary['graph_triggers'] = {oid: triggers[oid] for oid in pending if oid in triggers}
    if probes := result.get('reentry_probes'):
        summary['reentry_probes'] = probes
    if hq := result.get('interaction_issue_quotes'):
        summary['interaction_issue_quotes'] = hq
    return summary


OBSERVATION_VIEWS = {
    'seed': seed_observation,
    'plan': plan_observation,
    'extend': plan_observation,
    'diff': diff_observation,
}


class EvolutionAgent(DefaultAgent):
    def __init__(self, model, env, *, workspace, policy, round_id, issue, memory, log, redact, **config):
        super().__init__(model, env, **config)
        self.workspace = workspace
        self.redact = redact
        self.log = log
        self.warned_about_early_edits = False
        self._started_at = time.monotonic()
        self._wall_limit = float(config.get('wall_time_limit_seconds') or 5400.0)
        self._step_limit = float(config.get('step_limit') or 200.0)
        self._steps_taken = 0

        def budget_fraction():
            t_frac = (time.monotonic() - self._started_at) / max(1.0, self._wall_limit)
            s_frac = self._steps_taken / max(1.0, self._step_limit)
            return max(t_frac, s_frac)

        self.controller = None if policy == 'HIST' else IOIController(
            policy, round_id, issue, workspace, memory, self.record, budget_fn=budget_fraction
        )
        if policy == 'HIST' and memory:
            raise ValueError('HIST cannot restore agent memory')

    def record(self, kind, value):
        with self.log.open('a', encoding='utf-8') as out:
            out.write(self.redact(json.dumps({'event': kind, 'value': value}, ensure_ascii=True)) + '\n')

    def run(self, task='', **kwargs):
        if self.controller:
            instructions = INSTRUCTIONS
            if self.controller.mode == 'GRAPH':
                instructions += '\n' + GRAPH_V4_IMPACT_INSTRUCTIONS
            if getattr(self.model, 'with_controller', False):
                self.config.instance_template = self.config.instance_template.replace(
                    'AT LEAST ONE bash tool call', 'AT LEAST ONE tool call (bash or ioi)'
                )
            passages = '\n'.join(
                f'{num}. {" ".join(blk.split())[:90]}' for num, blk in self.controller.issue_passages.items()
            )
            task += '\n\n## Agent tool workflow (GRAPH-v4)\n' + instructions
            if passages:
                task += '\n\nIssue passage IDs for seed context entries:\n' + passages
        return super().run(task, **kwargs)

    def action(self, action):
        self._steps_taken += 1
        cmd = action['command'].strip()
        if cmd.startswith('ioi '):
            try:
                result = self.controller.command(cmd[4:])
                view = OBSERVATION_VIEWS.get(cmd[4:].split(' ', 1)[0])
                if view:
                    result = view(result)
                return observation(json.dumps(result, ensure_ascii=True))
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                return observation(f'Controller rejected command: {error}', 1)
        try:
            result = self.env.execute(action)
        except Submitted:
            blocker = self.controller.submission_blocker()
            if blocker:
                self.record('submission_blocked', blocker)
                return observation(blocker, 1)
            raise
        if not self.controller.planned and not self.warned_about_early_edits:
            _, paths = self.workspace.snapshot()
            if paths:
                self.warned_about_early_edits = True
                self.record('preplan_edits_preserved', {'changed_paths': paths})
                next_verb = 'plan' if self.controller.seeded else 'seed'
                notice = f'IOI: Draft edits kept. Call ioi {next_verb!r} next.'
                return {**result, 'output': f'{notice}\n\n{result["output"]}'}
        return result

    def execute_actions(self, message):
        if self.controller is None:
            return super().execute_actions(message)
        outputs = [self.action(a) for a in message.get('extra', {}).get('actions', [])]
        return self.add_messages(*self.model.format_observation_messages(message, outputs, self.get_template_vars()))

    def export_state(self):
        if self.controller is None or not self.controller.planned:
            return None
        return self.controller.graph.snapshot()

    def serialize(self, *extra):
        value = super().serialize(*extra)
        value['info']['actual_cost'] = None
        return json.loads(self.redact(json.dumps(value, default=str)))
