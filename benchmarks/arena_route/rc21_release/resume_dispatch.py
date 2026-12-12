"""Arm the release's original field schedule with the corrected pre-game diagnostic dependency."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
P = json.loads((HERE/"protocol.json").read_text())
RESULTS = HERE.parents[2]/"results/arena-route"


def main():
    version = sys.argv[1] if len(sys.argv)==2 else "v2"
    if version not in ("v2","v3"):
        raise ValueError("No approved pre-field correction for this version")
    gate = "gate-" + version
    amended = "rc21-matched-work-20261202-" + version
    local = RESULTS/P["id"]
    if (local/(gate+"-dispatch.json")).exists():
        raise FileExistsError("The corrected gate already has a dispatch receipt")
    if not all((local/f).is_file() for f in ("qualified.json","error.json")):
        raise ValueError("Fetch and preserve the prior qualification and hold first")
    old = json.loads((RESULTS/P["matchedWork"]/"dispatch.json").read_text())["inputs"]
    new = json.loads((RESULTS/amended/"dispatch.json").read_text())["inputs"]
    native = lambda entries: {k:v for k,v in entries.items() if k.startswith(("rc21_candidate/","rc21_paired_expansion/"))}
    if not native(old) or native(old)!=native(new):
        raise ValueError("Diagnostic protocol correction changed native inputs")
    data=(HERE/"resume_gate.py").read_bytes()
    sha=hashlib.sha256(data).hexdigest()
    target=json.loads((local/"dispatch.json").read_text())["remote"]
    detach=f"nohup python3 -Bu {gate}.py </dev/null >{gate}.log 2>&1 & echo $!"
    command=("umask 077 && cd "+shlex.quote(target)+f" && mkdir {gate}-receipt"
             +f" && cat >{gate}-receipt/driver.py && test "+sha+f" = \"$(sha256sum {gate}-receipt/driver.py | cut -d' ' -f1)\""
             +f" && ln {gate}-receipt/driver.py {gate}.py && sh -c "+shlex.quote(detach))
    pid=int(subprocess.check_output([sys.executable,HERE.parent/"tools/remote.py","--stdin",command],input=data))
    with (local/(gate+"-dispatch.json")).open("x") as receipt:
        json.dump(dict(pid=pid,sourceSHA256=sha,priorDependency=P["matchedWork"],
                       dependency=amended,packageSHA256=json.loads((local/"qualified.json").read_text())["sha256"]),
                  receipt,indent=2)
    print(pid)


if __name__=="__main__":
    main()

