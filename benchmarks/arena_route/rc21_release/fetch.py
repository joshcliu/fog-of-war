"""Read the detached production qualification and archive its immutable receipts and Linux ZIP."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/"protocol.json").read_text())
PROJECT = HERE.parents[2]
OUT = PROJECT/"results/arena-route"/PLAN["id"]
REMOTE = HERE.parent/"tools/remote.py"


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError(("Conflicting local artifact", path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",action="store_true")
    args = parser.parse_args()
    remote = shlex.quote(json.loads((OUT/"dispatch.json").read_text())["remote"])
    probe = """
import base64, hashlib, json
from pathlib import Path
home=Path(".")
def get(p):
    return json.loads(p.read_text()) if p.is_file() else None
status=get(home/'progress.json') or {}
stage=status.get('stage')
detail=get(home/stage/'progress.json') if stage in ('safety','screen','confirmation') else None
earlier=get(home/'error.json')
versions=[key for key in ('gate-v2','gate-v3') if (home/(key+'-started.json')).is_file()]
err=get(home/(versions[-1]+'-error.json')) if versions else earlier
files=['started.json','qualified.json','admitted.json','mechanism.json','error.json','decision.json','sources.sha256']
for key in versions:
    files.extend([key+'.py',key+'-error.json',key+'-started.json'])
for n,stage_dir in [('safety','safety'),('screen','field'),('confirmation','field')]:
    if (home/n/'decision.json').is_file():
        files.extend([n+'/decision.json',n+'/'+stage_dir+'/verified.jsonl'])
sealed={}
for name in files:
    f=home/name
    if f.is_file():
        raw=f.read_bytes()
        sealed[name]=[hashlib.sha256(raw).hexdigest(),base64.b64encode(raw).decode()]
print(json.dumps(dict(status=status,detail=detail,error=err,originalHold=earlier if versions else None,files=sealed)))
"""
    result = json.loads(subprocess.check_output([sys.executable,REMOTE,"--stdin","cd "+remote+" && python3 -"],input=probe,text=True))
    for name,(expected,blob) in result.pop("files").items():
        raw=base64.b64decode(blob,validate=True)
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(("Artifact SHA256",name))
        save(OUT/name,raw)
    print(json.dumps(result))
    if not args.package:
        return
    info = json.loads((OUT/"qualified.json").read_text())
    archive = PROJECT/"dist/fogitos-v11-rc21-paired-expansion.zip"
    expected = info["sha256"]
    if info["archive"] != PLAN["candidate"]+".zip":
        raise ValueError("Unexpected Linux ZIP name")
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
            path = Path(tmp)/archive.name
            with path.open("xb") as handle:
                subprocess.run([sys.executable,REMOTE,"cat "+remote+"/"+shlex.quote(info["archive"])],stdout=handle,check=True)
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("Incomplete Linux archive transfer")
            os.link(path,archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("Local archive conflict")
    save(archive.with_suffix(".zip.sha256"),(expected+"  "+archive.name+"\n").encode())
    print("Qualified Linux package",archive.name,expected)


if __name__ == "__main__":
    main()

