"""Seal all source inputs and schedule exactly one prospective RC21 study."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

from comparison import admission

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[2] / "results/arena-route"
NAMES = ("README.md", "protocol.json", "study.py", "grade.py", "runtime.py", "comparison.py",
         "lab.py", "seeds.inc", "test_comparison.py", "test_grade.py", "preflight.py")


def main():
    plan = json.loads((HERE / "protocol.json").read_text())
    if admission(RESULTS / plan["stockAudit"]) != plan["auditDecisionSHA256"]:
        raise ValueError("Local stock audit evidence does not clear the sealed gate")
    pkg = HERE.parent / "rc21_candidate"
    native = [p for p in pkg.iterdir() if p.is_file() and p.suffix in (".hpp",".cpp",".inc",".py",".json")]
    if not (pkg / "install.py").is_file() or not any(p.suffix in (".hpp",".inc") for p in native):
        raise ValueError("Missing native LABWORK adapter")
    files = {name:(HERE / name).read_bytes() for name in NAMES}
    preflight=(RESULTS / plan["id"] / "preflight.json").read_bytes()
    checked=json.loads(preflight)
    if checked["qualifiedGate"] != plan["auditDecisionSHA256"]:
        raise ValueError("Missing predispatch Linux dependency verification")
    files["preflight.json"]=preflight
    for path in [*native, HERE.parent / "rc21_paired_expansion/install.py", HERE.parent / "rc21_paired_expansion/paired_audit.inc"]:
        files[str(path.relative_to(HERE.parent))] = path.read_bytes()
    for name, signature in checked["native"].items():
        if hashlib.sha256(files[name]).hexdigest() != signature:
            raise ValueError(("Native inputs differ from verified preflight",name))
    manifest = {name:hashlib.sha256(data).hexdigest() for name,data in files.items()}
    files["manifest.json"] = json.dumps(manifest,sort_keys=True,indent=2).encode()
    local = RESULTS / plan["id"]
    local.mkdir(exist_ok=True)
    if (local / "dispatch.json").exists():
        raise FileExistsError("Study already has a dispatch receipt")
    packet = io.BytesIO()
    with tarfile.open(fileobj=packet,mode="w:gz") as tar:
        for name, data in files.items():
            f = tarfile.TarInfo(name)
            f.size = len(data)
            tar.addfile(f, io.BytesIO(data))
    target = "/mnt/md0/jcliu/fow-arena-route/runs/" + plan["id"]
    command = ("umask 077 && mkdir " + shlex.quote(target) + " && cd " + shlex.quote(target)
               + " && tar xzf - && sh -c " + shlex.quote("nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!"))
    pid = int(subprocess.check_output([sys.executable,HERE.parent / "tools/remote.py","--stdin",command],input=packet.getvalue()))
    with (local / "dispatch.json").open("x") as out:
        json.dump(dict(pid=pid,remote=target,inputs=manifest),out,indent=2)
    print(plan["id"],pid)


if __name__ == "__main__":
    main()
