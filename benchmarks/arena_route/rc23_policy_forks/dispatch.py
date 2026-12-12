"""Stage one immutable policy-rival experiment on the authenticated Sketch5 host."""
import ast
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
from support import HERE, LEGACY, PLAN, PREVIOUS, runtime, sha256
from comparison import admission

RESULTS = HERE.parents[2] / "results/arena-route"
OUT = RESULTS / PLAN["id"]
BASE = runtime.BASE / "runs"
REMOTE = [sys.executable, HERE.parent / "tools/remote.py"]


def read(path):
    return json.loads(path.read_text())


def checked_sources():
    release = read(HERE.parent / "rc23_release/protocol.json")
    previous = RESULTS / PLAN["priorStudy"]
    upstream = read(previous / "manifest.json")
    if (admission(RESULTS / PLAN["stockAudit"]) != PLAN["auditDecisionSHA256"]
            or sha256(previous / "closed.jsonl") != PLAN["priorLedgerSHA256"]
            or read(previous / "decision.json")["passed"]):
        raise ValueError("Wrong upstream decision or ledger")
    hashes = {str(runtime.BASE / p): v for p,v in release["dependencySHA256"].items()}
    native = release["nativeSourcesSHA256"]
    if not {"rc23_candidate/install.py","rc23_candidate/fixture.cpp"} <= set(native):
        raise ValueError("Candidate sources are not frozen")
    files = {}
    for p,h in native.items():
        path = HERE.parent / p
        if sha256(path) != h:
            raise ValueError(("Native file changed", p))
        files[p] = path.read_bytes()
    for name,h in runtime.ZIP_HASH.items():
        hashes[str(runtime.BASE / "release" / (name + ".zip"))] = h
    old = "rc21-matched-work-20261202-v3"
    old_inputs = read(RESULTS / old / "dispatch.json")["inputs"]
    for p in ("runtime.py","lab.py","comparison.py","seeds.inc"):
        if sha256(LEGACY / p) != old_inputs[p]:
            raise ValueError(("Legacy helper changed", p))
        hashes[str(BASE / old / p)] = old_inputs[p]
    for p in ("decision.json","closed.jsonl","progress.json","manifest.json"):
        hashes[str(BASE / previous.name / p)] = sha256(previous / p)
    for p in ("experiment.py","score22.py","run_study.py"):
        if sha256(PREVIOUS / p) != upstream[p]:
            raise ValueError(("Frozen RC22 helper changed", p))
        hashes[str(BASE / previous.name / p)] = upstream[p]
        files[p] = (PREVIOUS / p).read_bytes()
    # Retain the exact admitted RC22 field, grader and allocator. Select the
    # new installer and scorer explicitly; both replacements must apply once.
    for p,old_text,new_text in (
            ("experiment.py", b'installer=HERE/"rc22_candidate/install.py"', b'installer=HERE/"rc23_candidate/install.py"'),
            ("run_study.py", b'from score22 import final, verify_origin', b'from score23 import final, verify_origin')):
        if files[p].count(old_text) != 1:
            raise ValueError(("Wrong frozen helper anchor", p))
        files[p] = files[p].replace(old_text,new_text)
    for p in ("support.py","protocol.json","score23.py"):
        files[p] = (HERE / p).read_bytes()
    return files, hashes


def fresh_and_ready(hashes):
    probe = """
import hashlib,json,re
from pathlib import Path
base=Path(jobdir).parent
def digest(path):
    with Path(path).open('rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()
for name,expected in hashes.items():
    if digest(name)!=expected: raise ValueError(("Remote dependency changed",name))
if Path(jobdir).exists(): raise ValueError(("Run already exists",jobdir))
def seeds(obj,label=""):
    if isinstance(obj,dict):
        for k,v in obj.items(): yield from seeds(v,k)
    elif isinstance(obj,list):
        for v in obj: yield from seeds(v,label)
    elif "seed" in label.lower():
        yield from (int(t.replace("_","")) for t in re.findall(r'(?<![0-9])4[0-9_]{9,15}(?![0-9])',str(obj)))
seen=[]
for path in sorted([*base.glob('*/protocol.json'),*base.glob('*/plan.json')]):
    seen.append(str(path.relative_to(base)))
    for n in seeds(json.loads(path.read_text())):
        if any(a<=n<=b for a,b in bands): raise ValueError(("Reused range",path,n))
print(json.dumps(dict(dependencies=len(hashes),historicalProtocols=len(seen),bands=bands)))
"""
    offset = PLAN["origins"]["opponentOffset"]
    origins = PLAN["origins"]["firstSeed"]
    suffix = PLAN["repeats"]["firstSeed"]
    fixture = PLAN["fixture"]["firstSeed"]
    bands = [(origins,origins+31),(suffix,suffix+63*4000+1999),(fixture,fixture+30000)]
    bands += [(lo+offset,hi+offset) for lo,hi in bands]
    directory = str(BASE / PLAN["id"])
    src = f"jobdir={directory!r}\nhashes={hashes!r}\nbands={bands!r}\n" + probe
    return json.loads(subprocess.check_output([*REMOTE,"--stdin","python3 -B -"],input=src,text=True))


def main():
    OUT.mkdir(exist_ok=True)
    if (OUT / "dispatch.json").exists():
        raise FileExistsError("This study already has a dispatch receipt")
    files, dependencies = checked_sources()
    ready = fresh_and_ready(dependencies)
    files["preflight.json"] = json.dumps(dict(probe=ready, remoteInputs=dependencies),indent=2,sort_keys=True).encode()
    hashes = {p:hashlib.sha256(b).hexdigest() for p,b in files.items()}
    files["manifest.json"] = json.dumps(hashes,indent=2,sort_keys=True).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w:gz") as tar:
        for name,body in files.items():
            if name.endswith(".py"):
                ast.parse(body,name)
            item = tarfile.TarInfo(name)
            item.size = len(body)
            tar.addfile(item,io.BytesIO(body))
    directory = str(BASE / PLAN["id"])
    command = ("umask 077 && mkdir " + shlex.quote(directory) + " && cd " + shlex.quote(directory)
               + " && tar xzf - && sh -c " + shlex.quote("nohup python3 -Bu run_study.py </dev/null >controller.log 2>&1 & echo $!"))
    pid = int(subprocess.check_output([*REMOTE,"--stdin",command],input=buf.getvalue()))
    with (OUT/"dispatch.json").open("x") as f:
        json.dump(dict(pid=pid,remote=directory,inputs=hashes),f,indent=2)
    print(PLAN["id"],pid,hashes["protocol.json"],ready)


if __name__ == "__main__":
    main()
