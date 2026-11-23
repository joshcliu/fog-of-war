"""Assemble the Linux policy tested by the field while verifying the submitted parent."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

PARENT="c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"
def digest(data):return hashlib.sha256(data).hexdigest()

def package(parent,study,dest,mode):
    if mode not in ("threat","combined","response"):raise ValueError(mode)
    receipt=json.loads((study/"build.json").read_bytes())
    if receipt["parent"]!=PARENT or digest(parent.read_bytes())!=PARENT:raise ValueError("wrong v7 parent")
    with ZipFile(parent) as z:
        records={i.filename:(i.external_attr,z.read(i)) for i in z.infolist()}
    brain=(study/"brain").read_bytes()
    if not brain.startswith(b"\x7fELF") or digest(brain)!=receipt["brain"]:raise ValueError("incorrect Linux binary")
    records["bin/brain"]=(records["bin/brain"][0],brain)
    if mode=="response" and "response_weights.hpp" not in receipt["sources"]:raise ValueError("missing learned response weights")
    for name,h in receipt["sources"].items():
        raw=(study/"sources"/name).read_bytes()
        if digest(raw)!=h:raise ValueError(name)
        records["native/"+name]=(0o100644<<16,raw)
    attr,launcher=records["launch.py"];code=launcher.decode()
    marker='        FOW_TACTICAL32="tactical",'
    assert code.count(marker)==code.count('checkpoint="fogitos-tactical32"')==1
    flags='        FOGITOS_HIDDEN_REPLY="1",\n'
    if mode in ("combined","response"):flags+='        FOGITOS_HIDDEN_MOBILITY="1",\n'
    profile="v7-hidden-reply-"+mode+"-research"
    code=code.replace(marker,flags+marker).replace('checkpoint="fogitos-tactical32"',f'checkpoint="{profile}"')
    compile(code,"launch.py","exec")
    records["launch.py"]=(attr,code.encode())
    records["research-parent.json"]=(0o100644<<16,(json.dumps(dict(mode=mode,parent=PARENT,brain=receipt["brain"]),sort_keys=True)+"\n").encode())
    records.pop("SHA256SUMS")
    manifest="".join(f"{digest(raw)}  {n}\n" for n,(_,raw) in sorted(records.items()))
    records["SHA256SUMS"]=(0o100644<<16,manifest.encode())
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as d:
        p=Path(d)/"release.zip"
        with ZipFile(p,"w") as z:
            for n,(perm,raw) in sorted(records.items()):
                info=ZipInfo(n,(2026,11,23,0,0,0));info.create_system=3;info.external_attr=perm
                z.writestr(info,raw)
        with ZipFile(p) as z:
            assert z.testzip() is None
            for line in z.read("SHA256SUMS").decode().splitlines():
                h,n=line.split("  ",1);assert digest(z.read(n))==h
        sha=digest(p.read_bytes())
        if dest.exists() and digest(dest.read_bytes())!=sha:raise FileExistsError(dest)
        p.replace(dest)
        return sha
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for name in ("parent","study","dest"):ap.add_argument(name,type=Path)
    ap.add_argument("mode",choices=["threat","combined","response"])
    a=ap.parse_args();print(package(a.parent,a.study,a.dest,a.mode))
