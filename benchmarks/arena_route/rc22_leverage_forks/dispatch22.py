"""Verify the Linux run inputs and seed reservations before staging an isolated job."""
import ast
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
from support import HERE,LEGACY,PLAN,runtime,sha256,streams
from comparison import admission

ROOT=HERE.parents[2]
OUT=ROOT/"results/arena-route"
RUN=OUT/PLAN["id"]
BASE=runtime.BASE
OLD="rc21-matched-work-20261202-v3"
REMOTE=[sys.executable,HERE.parent/"tools/remote.py"]


def data(path):
    return json.loads(path.read_text())


def preflight():
    release=data(HERE.parent/"rc22_release/protocol.json")
    native=release["nativeSourcesSHA256"]
    for p,fp in native.items():
        if sha256(HERE.parent/p)!=fp:
            raise ValueError(("Changed native source",p))
    prior=data(OUT/OLD/"dispatch.json")["inputs"]
    paths={str(BASE/r):v for r,v in release["dependencySHA256"].items()}
    for name in ("runtime.py","lab.py","comparison.py","seeds.inc"):
        if sha256(LEGACY/name)!=prior[name]:
            raise ValueError(("Legacy runtime differs",name))
        paths[str(BASE/"runs"/OLD/name)]=prior[name]
    for name,fp in runtime.ZIP_HASH.items():
        paths[str(BASE/"release"/(name+".zip"))]=fp
    if admission(OUT/PLAN["stockAudit"])!=PLAN["auditDecisionSHA256"] or data(OUT/OLD/"decision.json")["passed"]:
        raise ValueError("Invalid ancestor evidence")
    for r in [OUT/OLD/"decision.json",OUT/OLD/"closed.jsonl"]:
        paths[str(BASE/"runs"/OLD/r.name)]=sha256(r)
    def probe(src):
        return json.loads(subprocess.check_output([*REMOTE,"--stdin","python3 -B -"],input=src,text=True))
    # Scan prior registered seed families, omit auxiliary metric counts and the new protocol itself.
    src="""
import json,hashlib,re
from pathlib import Path
from itertools import chain
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def scan(obj,key=''):
 if isinstance(obj,dict):
  for k,v in obj.items():yield from scan(v,k)
 elif isinstance(obj,list):
  for v in obj:yield from scan(v,key)
 elif 'seed' in key.lower() and isinstance(obj,(int,str)):
  for n in re.findall(r'(?<![0-9])4[0-9_]{9,15}(?![0-9])',str(obj)):
   yield int(n.replace('_',''))
base=Path('/mnt/md0/jcliu/fow-arena-route/runs')
for path,digest in FILES.items():
 if sha(Path(path))!=digest:raise ValueError(('Changed shared dependency',path))
conflict=[]; files=[]
for p in chain(base.glob('*/protocol.json'),base.glob('*/plan.json')):
 if p.parent.name.startswith('rc22-'):continue
 files.append(str(p.relative_to(base)))
 for n in scan(json.loads(p.read_text())):
  if any(a<=n<=b for a,b in BANDS):
   conflict.append([str(p),n])
if conflict:raise ValueError(('Historical seed collision',conflict))
if (base/RUNID).exists():raise ValueError(('Existing job',RUNID))
print(json.dumps(dict(historicalSeedProtocols=len(files),sha256=hashlib.sha256('\\n'.join(sorted(files)).encode()).hexdigest(),dependencyCount=len(FILES))))
"""
    # Reserved disjoint intervals including historical opponent role offsets.
    bands=[(4231000001,4231000032),(4232000001,4232000032),(4234000001,4234254000),(4235000001,4235254000),
           (4238000001,4238030001),(4239000001,4239030001)]
    readback=probe(src.replace("FILES",repr(paths)).replace("BANDS",repr(bands)).replace("RUNID",repr(PLAN["id"])))
    return dict(qualifiedGate=PLAN["auditDecisionSHA256"],native=native,remoteInputs=paths,bands=bands,probe=readback)


def main():
    RUN.mkdir(exist_ok=True)
    if (RUN/"dispatch.json").exists():raise FileExistsError("Already dispatched")
    p=preflight()
    source_names=("protocol.json","support.py","experiment.py","score22.py","run_study.py")
    files={name:(HERE/name).read_bytes() for name in source_names}
    files.update({rel:(HERE.parent/rel).read_bytes() for rel in p["native"]})
    files["preflight.json"]=json.dumps(p,indent=2,sort_keys=True).encode()
    manifest={name:hashlib.sha256(buf).hexdigest() for name,buf in files.items()}
    files["manifest.json"]=json.dumps(manifest,indent=2,sort_keys=True).encode()
    for name in source_names:
        if name.endswith(".py"):ast.parse(files[name],name)
    packet=io.BytesIO()
    with tarfile.open(fileobj=packet,mode="w:gz") as tar:
        for name,buf in files.items():
            info=tarfile.TarInfo(name)
            info.size=len(buf)
            tar.addfile(info,io.BytesIO(buf))
    directory=str(BASE/"runs"/PLAN["id"])
    command=("umask 077 && mkdir "+shlex.quote(directory)+" && cd "+shlex.quote(directory)
           +" && tar xzf - && sh -c "+shlex.quote("nohup python3 -Bu run_study.py </dev/null >controller.log 2>&1 & echo $!"))
    pid=int(subprocess.check_output([*REMOTE,"--stdin",command],input=packet.getvalue()))
    with (RUN/"dispatch.json").open("x") as f:json.dump(dict(pid=pid,remote=directory,inputs=manifest),f,indent=2)
    print(PLAN["id"],pid,manifest["protocol.json"],p["probe"])


if __name__=="__main__":
    main()
