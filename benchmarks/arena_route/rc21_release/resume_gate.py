"""Resume only the untouched field panel after a pre-game dependency correction."""
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import study
from release import digest

OLD = "rc21-matched-work-20261202-v1"
VERSION = Path(__file__).stem
if VERSION not in ("gate-v2", "gate-v3"):
    raise ValueError("Use the sealed, versioned remote gate driver")
NEW = "rc21-matched-work-20261202-" + VERSION.removeprefix("gate-")


def main():
    marker = HERE/(VERSION+"-started.json")
    with marker.open("x") as out:
        json.dump(dict(time=time.time(),pid=os.getpid(),dependency=NEW),out)
    if any(key.startswith("FOW_") for key in os.environ):
        raise ValueError("Unexpected inherited player override")
    old = study.RUNS/OLD
    new = study.RUNS/NEW
    if not (old/"error.json").is_file() or (old/"closed.jsonl").exists() or list(old.glob("lab-build/origin-*")):
        raise ValueError("Original diagnostic did not halt before any sampled origin")
    if VERSION == "gate-v3":
        second = study.RUNS/"rc21-matched-work-20261202-v2"
        if (not (HERE/"gate-v2-error.json").is_file() or not (second/"error.json").is_file()
                or (second/"closed.jsonl").exists() or list(second.glob("lab-build/origin-*"))):
            raise ValueError("Second diagnostic must have stopped before any sampled origin")
    prior = json.loads((HERE/"error.json").read_text())
    if "Matched-work infrastructure error" not in prior["error"] or any((HERE/s).exists() for s in study.STAGES):
        raise ValueError("Original strength controller did not stop before field play")
    if (HERE/"admitted.json").exists() or (HERE/"decision.json").exists():
        raise ValueError("A field decision already exists")
    original = json.loads((old/"protocol.json").read_text())
    corrected = json.loads((new/"protocol.json").read_text())
    if original.pop("id") != OLD or corrected.pop("id") != NEW:
        raise ValueError("Unexpected dependency identity")
    corrected.pop("preFieldCorrection")
    if VERSION == "gate-v3":
        if (digest(new/"protocol.json") != "9a8405b5f800be0e47c4e91ecf4347ce46e30a5555531cc69483536bff634951"
                or corrected.pop("reuseCleanBuild") != "rc21-matched-work-20261202-v2"):
            raise ValueError("The approved fixture-only v3 amendment changed")
        corrected.pop("twinQualification")
    if original != corrected:
        raise ValueError("The replacement changed the research protocol")
    manifests=[json.loads((d/"manifest.json").read_text()) for d in (old,new)]
    for manifest in manifests:
        for n,sha in manifest.items():
            if n.startswith(("rc21_candidate/","rc21_paired_expansion/")) and digest(HERE/n)!=sha:
                raise ValueError(("The tested native source changed",n))
    import subprocess
    subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],cwd=HERE,check=True)
    for rel, sha in study.P["dependencySHA256"].items():
        if digest(study.ROOT / rel) != sha:
            raise ValueError(("Changed dependency",rel))
    sys.path.insert(0,str(study.RUNS/"rc12c-overnight-belief-20261201-v1"))
    sys.path.insert(0,str(study.RUNS/"rc17-private-reply-20261201-v2"))
    import overnight as legacy
    host = legacy.host
    host.HERE = legacy.HERE = HERE
    legacy.P = host.PLAN = study.P
    receipt=json.loads((HERE/"qualified.json").read_text())
    host.verify(HERE/study.P["candidate"],receipt["sha256"])
    if digest(HERE/study.P["candidate"]/"bin/brain")!=receipt["brain"]:
        raise ValueError("Release executable changed")
    for name,sha in {study.P["base"]:study.P["baseSHA256"],**study.P["opponentHashes"]}.items():
        host.verify(study.ROOT/"release"/name,sha)
    study.check_seed_reservations()
    study.P["matchedWork"]=NEW
    if study.independent_gate(host,receipt):
        study.field(host,legacy,receipt)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        with (HERE/(VERSION+"-error.json")).open("x") as out:
            json.dump(dict(time=time.time(),error=repr(exc)),out)
        raise

