"""Launch original lifecycle groups with the main45 Plan B budgets."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parent
tasks = sorted(p.name for p in (root / 'tasks').iterdir() if p.is_dir())
parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=['CUR', 'HIST', 'GRAPH', 'E'])
parser.add_argument('--tasks', nargs='+', choices=tasks, default=tasks)
parser.add_argument('--tag', default='pilot')
parser.add_argument('--plan', action='store_true', help='print plan without Docker or API')
args = parser.parse_args()
if not re.fullmatch('[a-zA-Z0-9_-]+', args.tag) or len(set(args.tasks)) != len(args.tasks):
    parser.error('Invalid tag or duplicate tasks')
model = os.getenv('DS_MODEL', 'deepseek-v4.1-flash')
exp = f'{args.tag}-{args.mode}'
groups = []
for code in args.tasks:
    task = root / 'tasks' / code
    rounds = json.loads((task / 'chain.json').read_text(encoding='utf-8-sig'))['active']
    groups.append(dict(id=f'{code}-{args.mode}', chain=code, condition=args.mode, kind='life',
                       model=model, rounds=rounds, start_patches=[], requests=200, seconds=5400))
plan = json.dumps(dict(name=exp, max_parallel=1, groups=groups), indent=2)
if args.plan:
    print(plan)
    sys.exit()
if sys.platform != 'linux' or sys.version_info < (3, 12):
    parser.error('Use Linux or WSL2 with Python 3.12+')
env = os.environ.copy()
key = env.pop('DS_API_KEY', '').strip()
if not key or not env.get('DS_BASE_URL') or not model:
    parser.error('Set DS_API_KEY, DS_BASE_URL and DS_MODEL')
env.update(PYTHONPATH=str(root / 'framework/src'), PYTHONUTF8='1',
           LITELLM_LOCAL_MODEL_COST_MAP='True', MSWEA_SILENT_STARTUP='1')
out = root / 'runs' / exp
plans = root / 'chains/local/experiments'
plans.mkdir(parents=True, exist_ok=True)
path = plans / (exp + '.json')
if out.exists() or path.exists():
    parser.error('Experiment exists, choose a fresh --tag')
subprocess.run(['docker', 'image', 'inspect', 'pg10:original'], env=env,
               stdout=subprocess.DEVNULL, check=True)
subprocess.run([sys.executable, '-c', 'import agent_controller.agent, agent_controller.model, stream_transport, yaml, runner'],
               cwd=root, env=env, check=True)
with path.open('x', encoding='utf8') as file:
    file.write(plan)
for group in groups:
    print(exp, group['id'], flush=True)
    subprocess.run([sys.executable, 'runner.py', 'run', exp, group['id']],
                   cwd=root, env=env, input=(key + '\n').encode(), check=True)
    for rid in group['rounds']:
        rd = out / group['id'] / rid
        execution = json.loads((rd / 'execution.json').read_text())
        result = json.loads((rd / 'evaluation.json').read_text())
        if not result['obligations'] or execution['outcome'].get('exit_status') != 'Submitted':
            raise SystemExit(f'Inspect {rd} before launching more families')
