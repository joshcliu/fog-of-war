"""Assemble a research-only Linux player from a frozen v7 archive and a verified field build."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

PARENT="c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"

def sha(raw): return hashlib.sha256(raw).hexdigest()

def package(parent,field,destination):
    if sha(parent.read_bytes())!=PARENT: raise ValueError("Incorrect v7 parent")
    receipt=json.loads((field/"build.json").read_text())
    if receipt["parent"]!=PARENT: raise ValueError("Build parent mismatch")
    with ZipFile(parent) as source:
        payload={k:source.read(k) for k in source.namelist() if k!="SHA256SUMS"}
        attrs={i.filename:i.external_attr for i in source.infolist()}
    brain=(field/"brain").read_bytes()
    if sha(brain)!=receipt["brain"] or not brain.startswith(b"\x7fELF"): raise ValueError("Linux brain mismatch")
    payload["bin/brain"]=brain
    for name,h in receipt["sources"].items():
        data=(field/"sources"/name).read_bytes()
        if sha(data)!=h:raise ValueError("Source mismatch: "+name)
        payload["native/"+name]=data
    profile="targeted-hidden-mobility-research" if "pressure.hpp" in receipt["sources"] else "hidden-mobility-research"
    launch=payload["launch.py"].decode()
    key='        FOW_TACTICAL32="tactical",'
    if launch.count(key)!=1:raise ValueError("Unexpected v7 launcher")
    payload["launch.py"]=launch.replace(key,'        FOGITOS_HIDDEN_MOBILITY="1",\n'+key).replace(
        'checkpoint="fogitos-tactical32"',f'checkpoint="v7-{profile}"').encode()
    payload["research-parent.json"]=(json.dumps(dict(parent=PARENT,brain=receipt["brain"],profile=profile),sort_keys=True)+"\n").encode()
    payload["SHA256SUMS"]="".join(f"{sha(raw)}  {name}\n" for name,raw in sorted(payload.items())).encode()
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        tmp=Path(folder)/"player.zip"
        with ZipFile(tmp,"w") as out:
            for name,raw in sorted(payload.items()):
                i=ZipInfo(name,(2026,11,22,0,0,0))
                i.create_system=3
                i.external_attr=attrs.get(name,0o100644<<16)
                out.writestr(i,raw)
        with ZipFile(tmp) as z:
            assert z.testzip() is None and z.read("bin/brain")==brain and len(z.namelist())==len(payload)
        h=sha(tmp.read_bytes())
        if destination.exists() and sha(destination.read_bytes())!=h:raise FileExistsError(destination)
        tmp.replace(destination)
    return h

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ("parent","field","output"):ap.add_argument(arg,type=Path)
    args=ap.parse_args()
    print(package(args.parent,args.field,args.output))
