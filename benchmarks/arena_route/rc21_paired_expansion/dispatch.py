"""Reserve an isolated study directory and send the sealed RC12c audit."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
FILES = ("protocol.json", "install.py", "paired_audit.inc", "fixture.cpp", "study.py", "audit_score.py")


def main():
    plan = json.loads((HERE / "protocol.json").read_text())
    data = {name: (HERE / name).read_bytes() for name in FILES}
    manifest = "".join(hashlib.sha256(blob).hexdigest() + "  " + name + "\n" for name, blob in data.items())
    data["sources.sha256"] = manifest.encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as bundle:
        for name, blob in data.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(blob)
            bundle.addfile(entry, io.BytesIO(blob))
    study = plan["id"]
    remote = "/mnt/md0/jcliu/fow-arena-route/runs/" + study
    local = HERE.parents[2] / "results/arena-route" / study
    local.mkdir(exist_ok=True)
    if (local / "dispatch.json").exists():
        raise FileExistsError("This study already has a dispatch receipt")
    detach = "nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!"
    command = (f"umask 077 && mkdir {shlex.quote(remote)} && cd {shlex.quote(remote)} && "
               "tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c " + shlex.quote(detach))
    pid = int(subprocess.check_output(["python3", HERE.parent / "tools/remote.py", "--stdin", command], input=buf.getvalue()))
    receipt = dict(study=study, pid=pid, sources=manifest, remote=remote)
    with (local / "dispatch.json").open("x") as out:
        json.dump(receipt, out, indent=2)
    print(study, pid)


if __name__ == "__main__":
    main()
