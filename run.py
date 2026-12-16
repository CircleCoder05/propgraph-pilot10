import argparse, hashlib, json, os, re, shutil, subprocess as sp, tarfile, tempfile, urllib.request
from pathlib import Path
from xml.etree import ElementTree
from agent_controller.policy import IOIController, INSTRUCTIONS, GRAPH_V4_IMPACT_INSTRUCTIONS
ROOT=Path(__file__).resolve().parent

def read(p):
    return p.read_text('utf-8-sig',errors='replace')

def save(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf8')

def docker(app,*args):
    return ['docker','run','--rm','--network=none','--memory=4g','--pids-limit=512','-v',str(app)+':/app',*args]

class Workspace:
    def __init__(self,app):
        self.app=app.resolve()
        self.old={}
        self.base=self.snapshot()[0]
        self.old=self.files.copy()
    def snapshot(self):
        self.files={p.relative_to(self.app).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.app.rglob('*') if not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(self.app)}
        tree=hashlib.sha256(json.dumps(self.files,sort_keys=True).encode()).hexdigest()
        return tree, sorted(k for k in self.old.keys()|self.files.keys() if self.old.get(k)!=self.files.get(k))
    def paths(self):
        return list(self.files)
    def read(self,path):
        p=(self.app/path).resolve()
        return read(p) if p.is_relative_to(self.app) and p.is_file() else None
    def check(self,cmd):
        r=sp.run(['docker','exec',self.cid,'timeout','100','bash','-lc',cmd],stdout=sp.PIPE,stderr=sp.STDOUT)
        return dict(output=r.stdout[-16000:].decode(errors='replace'),returncode=r.returncode)

def solve(app,rd,mode,r,issue,history,state,opt):
    def log(kind,data):
        with (rd/'trace.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps([kind,data],default=str),file=f)
    sysmsg="""You are a coding agent working in /app. Implement the current issue, preserving earlier contracts. Reply only with one bash command (multiline allowed), or exactly SUBMIT when finished. Commands run in separate shells. Write tests in /tmp. No git commits."""
    if mode=='GRAPH':
        sysmsg+='\n'+INSTRUCTIONS+'\n'+GRAPH_V4_IMPACT_INSTRUCTIONS
    messages=[dict(role='system',content=sysmsg),dict(role='user',content='Earlier issues:\n'+'\n'.join(history[:-1])+'\nCurrent issue:\n'+history[-1])]
    log('input',messages)
    w=Workspace(app)
    w.cid=sp.check_output(docker(app,'-d','pg10','sleep','infinity'),text=True).strip()
    try:
        step=0
        c=IOIController('GRAPH_V4',r,issue,w,state,log,budget_fn=lambda:step/opt.steps) if mode=='GRAPH' else None
        for step in range(opt.steps):
            req=urllib.request.Request(os.environ['DS_BASE_URL'].rstrip('/')+'/chat/completions',
                data=json.dumps(dict(model=os.environ['DS_MODEL'],messages=messages,stream=False)).encode(),
                headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['DS_API_KEY']})
            with urllib.request.urlopen(req,timeout=240) as res:
                response=json.load(res)
            log('usage',response.get('usage'))
            raw=response['choices'][0]['message']['content'].strip()
            messages.append(dict(role='assistant',content=raw))
            log('assistant',raw)
            cmd=re.sub(r'^\x60{3}(?:bash|sh|shell)?\n|\n\x60{3}$','',raw).strip()
            try:
                if cmd=='SUBMIT':
                    blocker=c.submission_blocker() if c else None
                    if not blocker:
                        return c.graph.snapshot() if c and c.planned else None
                    result=blocker
                elif cmd.startswith('ioi ') and c:
                    result=c.command(cmd[4:])
                else:
                    result=w.check(cmd)
            except (ValueError,TypeError,KeyError,AttributeError) as exc:
                result=str(exc)
            log('observation',result)
            messages.append(dict(role='user',content=json.dumps(result,ensure_ascii=False,default=str)[:16000]))
            while len(messages)>6 and sum(len(m['content']) for m in messages)>160000:
                del messages[2:4]
        raise RuntimeError('Step cap reached without submission')
    finally:
        sp.run(['docker','rm','-f',w.cid],stdout=sp.DEVNULL)

def grade(task,app,out,n):
    with tempfile.TemporaryDirectory(dir=out) as td:
        root=Path(td)
        shutil.copytree(app,root/'app',symlinks=True)
        shutil.copytree(task/'grader',root/'app/.reqbench')
        (root/'results').mkdir()
        cmd=docker(root/'app','-v',str(root/'results')+':/results','pg10','sh','/app/.reqbench/run.sh',str(n))
        with open(out/'grade.log','wb') as log:
            sp.run(cmd,stdout=log,stderr=log,timeout=300,check=True)
        xml=root/'results/replay.xml'
        shutil.copy(xml,out/'replay.xml')
        scores={i.attrib['name'].removeprefix('test_'):not any(c.tag in ('failure','error','skipped') for c in i) for i in ElementTree.parse(xml).iter('testcase')}
        if not any(k.startswith(f'R{n}_') for k in scores):raise ValueError(scores)
        save(out/'score.json',scores)
        print(task.name,n,sum(scores.values()),len(scores),flush=True)

def run(task,opt):
    meta=json.loads(read(task/'chain.json'))
    out=ROOT/'runs'/opt.tag/opt.mode/task.name
    out.mkdir(parents=True,exist_ok=True)
    history=[]
    state=None
    app=out/'work'
    with tempfile.TemporaryDirectory(dir=out) as td:
        app=Path(td)
        with tarfile.open(task/'upstream-base.tar.gz') as ar:
            if ar.pax_headers.get('comment')!=meta['base_commit']:raise ValueError(task)
            ar.extractall(app,filter='data')
        for n,r in enumerate(meta['active'],1):
            issue=read(task/f'rounds/{r}.md')
            e=task/f'explicit/{r}.md'
            if opt.mode=='E' and e.exists():issue+='\n'+read(e)
            history.append(r+'\n'+issue)
            rd=out/r
            rd.mkdir(exist_ok=True)
            if (rd/'submitted.json').exists():
                state=json.loads(read(rd/'submitted.json'))
                shutil.rmtree(app)
                shutil.copytree(rd/'repo',app,symlinks=True)
            else:
                state=solve(app,rd,opt.mode,r,issue,history,state,opt)
                shutil.copytree(app,rd/'repo',symlinks=True)
                save(rd/'submitted.json',state)
            if not (rd/'score.json').exists():grade(task,app,rd,n)

if __name__=='__main__':
    tasks={p.name:p for p in (ROOT/'tasks').iterdir() if p.is_dir()}
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['HIST','GRAPH','E'])
    parser.add_argument('--tasks',nargs='+',choices=sorted(tasks),default=sorted(tasks))
    parser.add_argument('--steps',type=int,default=100)
    parser.add_argument('--tag',default='pilot')
    opt=parser.parse_args()
    if not re.fullmatch('[a-zA-Z0-9_-]+',opt.tag):parser.error('invalid tag')
    for key in ['DS_BASE_URL','DS_MODEL','DS_API_KEY']:
        if not os.getenv(key):parser.error('missing '+key)
    for k in opt.tasks:run(tasks[k],opt)
