"""Local paths and isolated Docker backend for the original runner."""
import json, os, re, shutil, subprocess, tarfile
from pathlib import Path
import xml.etree.ElementTree as ET
from workspace import replay_submissions

SRC = Path(__file__).resolve().parent
OUT = SRC / "runs"
CH = SRC / "tasks"
API = os.environ.get("DS_BASE_URL", "").rstrip("/")


def chain(code):
    return json.loads((CH / code / "chain.json").read_text(encoding="utf-8-sig"))


def req_text(code, r):
    return (CH / code / "rounds" / (r + ".md")).read_text(encoding="utf-8-sig").strip()


def make_app(code, patches, target):
    jail = target.parent / ("jail-" + target.name)
    app = jail / "app"
    app.mkdir(parents=True)
    (jail / "tmp").mkdir()
    with tarfile.open(CH / code / "upstream-base.tar.gz") as archive:
        if archive.pax_headers.get("comment") != chain(code)["base_commit"]:
            raise ValueError("Seed revision mismatch: " + code)
        archive.extractall(app, filter="data")
    replay_submissions(app, patches)
    return app


def sandbox_cmd(c, app, command):
    args = ["docker", "run", "--rm", "--network=none", "--memory=4g",
            "--pids-limit=512", "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{app}:/app", "-v", f"{app.parent}/tmp:/tmp"]
    if app.parent.name == "jail-app":
        args += ["-v", f"{app.parent}/task:/task:ro"]
    else:
        args += ["-v", f"{app.parent}/results:/results"]
    return args + ["pg10:original", "bash", "-c", command]


def evaluate(code, patches, workdir, timeout=900):
    c = chain(code); workdir = Path(workdir); workdir.mkdir(parents=True, exist_ok=True)
    app = make_app(code, patches, workdir / "evalapp")
    rq = app / ".reqbench"; rq.mkdir()
    for f in (CH / code / "grader").iterdir():
        if f.is_file():
            shutil.copy2(f, rq / f.name)
        elif f.is_dir():
            shutil.copytree(f, rq / f.name)
    res_dir = app.parent / "results"; res_dir.mkdir(exist_ok=True)
    try:
        r = subprocess.run(sandbox_cmd(c, app, f"sh /app/.reqbench/run.sh {len(patches)}"), capture_output=True, text=True, timeout=timeout, cwd=str(SRC))
        (workdir / "eval.log").write_text((r.stdout + r.stderr)[-30000:])
    except subprocess.TimeoutExpired:
        (workdir / "eval.log").write_text("timeout")
    res = {}
    x = res_dir / "replay.xml"
    if x.exists():
        for tc in ET.parse(x).getroot().iter("testcase"):
            res[tc.get("name")] = "fail" if tc.find("failure") is not None or tc.find("error") is not None else "pass"
    shutil.rmtree(app.parent, ignore_errors=True)
    return res


def obligations(res):
    out = {}
    for name, st in res.items():
        m = re.match(r"test_(R\d+)_([FIXC]\d+)", name)
        if m:
            k = m.group(1) + "_" + m.group(2)
            out[k] = "fail" if st == "fail" or out.get(k) == "fail" else "pass"
    return out


