"""Seal production study sources, then start its single gated Linux controller."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent


def main():
    plan = json.loads((HERE/"protocol.json").read_text())
    paths = [HERE/name for name in ("study.py","release.py","protocol.json")]
    sibling = HERE.parent
    queue = sibling.parents[1]/"results/arena-route"
    audit = queue/plan["stockAudit"]
    if (hashlib.sha256((audit/"decision.json").read_bytes()).hexdigest() != plan["auditDecisionSHA256"]
            or hashlib.sha256((audit/"field/verified.jsonl").read_bytes()).hexdigest() != plan["auditLedgerSHA256"]
            or json.loads((audit/"decision.json").read_text())["passed"] is not True):
        raise ValueError("Independent stock opportunity audit is missing or did not pass")
    design = queue/plan["matchedWork"]/"dispatch.json"
    native = json.loads(design.read_text())["inputs"]
    names = [key for key in native if key.startswith(("rc21_candidate/","rc21_paired_expansion/"))]
    if "rc21_candidate/fixture.cpp" not in names:
        raise ValueError("The matched-work dispatch is missing the production qualification fixture")
    data = {p.name:p.read_bytes() for p in paths}
    for name in names:
        blob = (sibling/name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != native[name]:
            raise ValueError(("C++ mechanism differs from the dispatched equal-work experiment", name))
        data[name] = blob
    manifest = "".join(hashlib.sha256(b).hexdigest()+"  "+n+"\n" for n,b in sorted(data.items()))
    data["sources.sha256"] = manifest.encode()
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive,mode="w:gz") as tar:
        for name,blob in data.items():
            item = tarfile.TarInfo(name)
            item.size = len(blob)
            tar.addfile(item,io.BytesIO(blob))
    out = queue/plan["id"]
    out.mkdir(exist_ok=True)
    if (out/"dispatch.json").exists():
        raise FileExistsError("Existing dispatch receipt")
    remote = "/mnt/md0/jcliu/fow-arena-route/runs/"+plan["id"]
    detach = "nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!"
    cmd = ("umask 077 && mkdir "+shlex.quote(remote)+" && cd "+shlex.quote(remote)
           +" && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c "+shlex.quote(detach))
    pid = int(subprocess.check_output([sys.executable,sibling/"tools/remote.py","--stdin",cmd], input=archive.getvalue()))
    with (out/"dispatch.json").open("x") as stream:
        json.dump(dict(study=plan["id"], pid=pid, remote=remote, sources=manifest),stream,indent=2)
    print(plan["id"],pid)


if __name__ == "__main__":
    main()

