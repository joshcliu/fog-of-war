"""Fetch Linux RC23 qualification, native-source comparison and the exact qualified package."""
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
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
P=json.loads((HERE/"protocol.json").read_text())
PROJECT=HERE.parents[2]
OUT=PROJECT/"results/arena-route"/P["id"]
REMOTE=HERE.parent/"tools/remote.py"


def save(path,raw):
    try:
        with path.open("xb") as out:
            out.write(raw)
    except FileExistsError:
        if path.read_bytes()!=raw:
            raise ValueError(("Conflicting local receipt",path))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",action="store_true")
    options=parser.parse_args()
    target=shlex.quote(json.loads((OUT/"dispatch.json").read_text())["remote"])
    probe="""
import base64, hashlib, json
from pathlib import Path
p=Path.cwd()
plan=json.loads((p/'protocol.json').read_text())
progress=p/'progress.json'
sealed={f.name:base64.b64encode(f.read_bytes()).decode() for f in (p/k for k in
    ('started.json','sources.sha256','mechanism.json','qualified.json','error.json')) if f.is_file()}
diag=p.parent/plan['matchedWork']/'lab-build/build.json'
match=None
if diag.is_file() and (p/'qualified.json').is_file():
    b=json.loads(diag.read_text())
    q=json.loads((p/'qualified.json').read_text())
    code=b['packages'][plan['base']]['nativeBeforeLab']
    if q['nativeBeforeLab']!=code or q['installerSHA256']!=b['installer']:raise ValueError('Different native sources')
    match=dict(candidate=q['sha256'],diagnosticStudy=plan['matchedWork'],build=hashlib.sha256(diag.read_bytes()).hexdigest(),sourceFiles=len(code))
print(json.dumps(dict(progress=json.loads(progress.read_text()) if progress.is_file() else {},receipts=sealed,sourceMatch=match)))
"""
    result=json.loads(subprocess.check_output([sys.executable,REMOTE,"--stdin","cd "+target+" && python3 -"],text=True,input=probe))
    for name,blob in result.pop("receipts").items():
        save(OUT/name,base64.b64decode(blob,validate=True))
    if result["sourceMatch"]:
        save(OUT/"diagnostic-source-match.json",json.dumps(result["sourceMatch"],sort_keys=True,indent=2).encode())
    print(json.dumps(result))
    if not options.package:
        return
    info=json.loads((OUT/"qualified.json").read_text())
    if info["archive"]!=P["candidate"]+".zip":
        raise ValueError("Different archive name")
    archive=PROJECT/"dist/fogitos-v11-rc23-policy.zip"
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=archive.parent) as t:
            path=Path(t)/archive.name
            with path.open("xb") as out:
                subprocess.run([sys.executable,REMOTE,"cat "+target+"/"+shlex.quote(info["archive"])],stdout=out,check=True)
            if hashlib.sha256(path.read_bytes()).hexdigest()!=info["sha256"]:
                raise ValueError("ZIP transport hash mismatch")
            os.link(path,archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=info["sha256"]:
        raise ValueError("Archive already exists with another fingerprint")
    with ZipFile(archive) as package:
        members = [m for m in package.infolist() if not m.is_dir()]
        native_sources = {m.filename.removeprefix("native/"): hashlib.sha256(package.read(m)).hexdigest()
                          for m in members if m.filename.startswith("native/")}
        if (len(members) != len({m.filename for m in members}) or native_sources != info["nativeBeforeLab"]
                or hashlib.sha256(package.read("bin/brain")).hexdigest() != info["brain"]):
            raise ValueError("Fetched ZIP differs from the verified Linux native source or binary")
    save(archive.with_suffix(".zip.sha256"),(info["sha256"]+"  "+archive.name+"\n").encode())
    print("Linux package",archive.name,info["sha256"])


if __name__=="__main__":
    main()

