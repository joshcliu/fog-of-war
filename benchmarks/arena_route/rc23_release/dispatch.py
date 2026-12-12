"""Dispatch a single Linux RC23 package check using the native sources sealed by the fork study."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE=Path(__file__).resolve().parent
P=json.loads((HERE/"protocol.json").read_text())
RESULTS=HERE.parents[2]/"results/arena-route"


def main():
    source_manifest=P["nativeSourcesSHA256"]
    diag=RESULTS/P["matchedWork"]/"dispatch.json"
    if diag.is_file():
        other=json.loads(diag.read_text())["inputs"]
        if any(other.get(name)!=sha for name,sha in source_manifest.items()):
            raise ValueError("The dispatched fork study sealed a different native implementation")
    if "rc23_candidate/fixture.cpp" not in source_manifest:
        raise ValueError("No native fixture sealed in the diagnostic")
    data={name:(HERE/name).read_bytes() for name in ("study.py","protocol.json")}
    for name,sha in source_manifest.items():
        if name.startswith(("rc23_candidate/","rc22_candidate/","rc21_candidate/","rc21_paired_expansion/")):
            raw=(HERE.parent/name).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=sha:
                raise ValueError(("Diagnostic-native source drift",name))
            data[name]=raw
    manifest="".join(hashlib.sha256(b).hexdigest()+"  "+k+"\n" for k,b in sorted(data.items()))
    data["sources.sha256"]=manifest.encode()
    tar_bytes=io.BytesIO()
    with tarfile.open(fileobj=tar_bytes,mode="w:gz") as archive:
        for name,blob in data.items():
            entry=tarfile.TarInfo(name)
            entry.size=len(blob)
            archive.addfile(entry,io.BytesIO(blob))
    dest=RESULTS/P["id"]
    dest.mkdir(exist_ok=True)
    local=dest/"dispatch.json"
    if local.exists():
        raise FileExistsError("This package qualification has already been dispatched")
    remote="/mnt/md0/jcliu/fow-arena-route/runs/"+P["id"]
    detach="nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!"
    command=("umask 077 && mkdir "+shlex.quote(remote)+" && cd "+shlex.quote(remote)
             +" && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c "+shlex.quote(detach))
    pid=int(subprocess.check_output([sys.executable,HERE.parent/"tools/remote.py","--stdin",command],input=tar_bytes.getvalue()))
    with local.open("x") as out:
        json.dump(dict(study=P["id"],pid=pid,remote=remote,sources=manifest,matchStudy=P["matchedWork"]),out,indent=2)
    print(P["id"],pid)


if __name__=="__main__":
    main()

