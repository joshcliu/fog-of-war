"""Fetch immutable receipts, plus a timestamped status snapshot of the two v11 studies."""
import argparse
import datetime
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

from v11_posterior_dispatch import REMOTE, RESULTS, RUNS, SOURCES, protocol

# Only sealed stage ledgers or already-written one-shot files are copied by name.
READ = r"""
import io,json,sys,tarfile
from pathlib import Path
d=Path(sys.argv[1])
pid=(d/'controller.pid').read_text().strip()
status={'pid':int(pid),'alive':(Path('/proc')/pid).exists()}
for fn in ('progress.json','error.json','model-exit.json','output/result.json','output/decision.json','output/validation.jsonl','controller.log','checker.log'):
    p=d/fn
    if p.is_file():
        body=p.read_text()
        status[fn]=json.loads(body) if fn.endswith('.json') else body.splitlines()[-5:]
files=['protocol.json','inputs.json','sources.sha256','started.json','model-lease.json','model-exit.json','error.json',
       'mechanism.json','fixture.log','qualified.json','preflight.json','safety.json','decision.json','output/manifest.json',
       'pack/manifest.json','output/decision.json']
if (d/'safety.json').is_file(): files+=['safety/verified.jsonl']
if (d/'decision.json').is_file(): files+=['field/verified.jsonl']
if (d/'model-exit.json').is_file() and (d/'output/result.json').is_file():
    files+=['output/best.pt','output/result.json','output/validation.jsonl','output/split.json']
if d.name.startswith('v11-posterior-replay-'):
    files+=['output/preflight.json','output/inputs.json','output/binary_sha256.txt']
    if (d/'output/result.json').is_file():
        files+=['output/result.json','output/ledger.jsonl']
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as tar:
    data=json.dumps(status).encode()
    info=tarfile.TarInfo('status.json'); info.size=len(data)
    tar.addfile(info,io.BytesIO(data))
    for name in files:
        f=d/name
        if f.is_file(): tar.add(f,arcname=name,recursive=False)
"""


def fetch(kind, run_id=None):
    if run_id is None:
        run_id=json.loads(protocol(kind).read_text())["id"]
    local=RESULTS/run_id
    receipt=json.loads((local/"dispatch.json").read_text())
    directory=RUNS+"/"+run_id
    if receipt["remote"]!=directory:
        raise ValueError("Unexpected receipt")
    buffer=subprocess.check_output([*REMOTE, "--stdin", "python3 -B - "+shlex.quote(directory)],input=READ.encode())
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tarfile.open(fileobj=io.BytesIO(buffer),mode="r:gz") as archive:
        files={}
        for entry in archive:
            name=Path(entry.name)
            if name.is_absolute() or ".." in name.parts or not entry.isfile():
                raise ValueError(entry.name)
            data=archive.extractfile(entry).read()
            files[entry.name]=data
    hashes=json.loads(files["inputs.json"])
    if hashes!=receipt["inputs"] or hashlib.sha256(files["protocol.json"]).hexdigest()!=hashes["protocol.json"]:
        raise ValueError("Study inputs disagree with dispatch receipt")
    if "output/best.pt" in files:
        decision=json.loads(files["output/result.json"])
        if hashlib.sha256(files["output/best.pt"]).hexdigest()!=decision["model_sha256"]:
            raise ValueError("Model weights differ from graded checkpoint")
    status=json.loads(files.pop("status.json"))
    for name,data in files.items():
        path=local/name
        path.parent.mkdir(exist_ok=True,parents=True)
        if path.is_file():
            if path.read_bytes()!=data: raise ValueError(("Sealed receipt changed",path))
        else:
            with path.open("xb") as out: out.write(data)
    with (local/("status-"+stamp+".json")).open("x") as out: json.dump(status,out,indent=2)
    print(run_id)
    for name in ("progress.json","output/result.json","output/decision.json","error.json","model-exit.json"):
        item=status.get(name)
        if isinstance(item,dict) and "lanes" in item:
            item=dict(item,lanes=len(item["lanes"]))
        if item: print(name,json.dumps(item)[:2000])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studies",nargs="*",metavar="STUDY",help="matches, model, or replay")
    selected=parser.parse_args().studies
    if any(k not in SOURCES for k in selected):
        parser.error("unknown study")
    for kind in selected or SOURCES:
        if not selected:
            path=protocol(kind)
            if not path.is_file() or not (RESULTS/json.loads(path.read_text())["id"]/"dispatch.json").is_file():
                continue
        fetch(kind)
