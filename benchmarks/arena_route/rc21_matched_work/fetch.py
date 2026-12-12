"""Read a detached diagnostic, and fetch and independently grade the terminal evidence."""
import argparse
import datetime
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile

from comparison import COLORS, FAMILIES, sha256
from grade import final, verify_origin

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_text())
OUT = HERE.parents[2] / "results/arena-route" / PLAN["id"]
REMOTE = [sys.executable, HERE.parent / "tools/remote.py"]
STATUS = """
import json
from pathlib import Path
p = Path(".")
def read(name): return json.loads((p/name).read_text()) if (p/name).is_file() else None
rows=[json.loads(line) for line in (p/"closed.jsonl").read_bytes().splitlines()] if (p/"closed.jsonl").exists() else []
build=p/"lab-build"
qual={q.name:(q/"result.json").is_file() for q in build.glob("qual*") if q.is_dir()}
work=[json.loads(f.read_text()) for f in build.glob("origin-*/decision-*.json")]
complete=[entry for entry in work if not entry["incomplete"]]
covered={arm:sum(entry["completedCoverage"][arm] for entry in complete) for arm in ("independent","paired")}
fromStock={arm:sum(entry["answers"][arm]["proposal"]["moveA"]!=entry["answers"][arm]["move"] for entry in complete) for arm in ("independent","paired")}
from collections import Counter
switches=Counter()
for entry in complete:
 a=entry["answers"]["independent"]; b=entry["answers"]["paired"]; stock=a["proposal"]["moveA"]
 if a["move"]==stock and b["move"]==stock: category="bothStock"
 elif a["move"]==stock: category="pairedOnly"
 elif b["move"]==stock: category="independentOnly"
 elif a["move"]==b["move"]: category="bothSameNewMove"
 else: category="bothDifferentNewMoves"
 switches[category]+=1
logs=[]
failure=read("error.json")
if failure:
 for log in sorted((p/"logs").glob("*.log"),key=lambda z:z.stat().st_mtime,reverse=True)[:2]:
  logs.append([log.name,log.read_text(errors="replace")[-1400:]])
print(json.dumps(dict(state=read("progress.json"),failure=failure,completed=len(rows),
 partialChanged=sum(r["changed"] for r in rows),completeComparisons=sum(r["complete"] for r in rows),
 partialForkPoints={a:sum(r["points"][a] for r in rows) for a in ("independent","paired")},
 liveWork=dict(attempts=len(work),complete=len(complete),coverage=covered,movesDifferentFromStock=fromStock,switches=dict(switches),
               changed=sum(e["changed"] for e in complete),openAndClosedOrigins=len(list(build.glob("origin-*")))),
 writtenTails=len(list(build.glob("origin-*/tail-*.json.gz"))),qualifications=qual,errorLogs=logs,decision=read("decision.json"))))
"""


def immutable(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(("Conflicting stored evidence",path))
    else:
        with path.open("xb") as handle:
            handle.write(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true")
    opts = parser.parse_args()
    receipt=json.loads((OUT / "dispatch.json").read_text())
    base = shlex.quote(receipt["remote"])
    probe = subprocess.check_output([*REMOTE,"--stdin",f"cd {base} && python3 -B -"],input=STATUS,text=True)
    status = json.loads(probe)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    immutable(OUT / ("status-" + stamp + ".json"),json.dumps(status,indent=2).encode())
    state=status["state"] or {}
    print(json.dumps({**status, "state":{k:v for k,v in state.items() if k!="lanes"},"leasedLanes":len(state.get("lanes",[]))}))
    if not opts.archive:
        return
    if state.get("stage") != "complete" and not status["failure"]:
        raise ValueError("Wait for terminal state before requesting a sealed archive")
    # Frozen executables/models remain in their previously verified release archives.
    cmd = (f"cd {base} && tar --exclude='lab-build/packages' --exclude='lab-build/release' "
           "--exclude='__pycache__' -czf - .")
    with tempfile.TemporaryFile() as tmp:
        subprocess.run([*REMOTE,cmd],stdout=tmp,check=True)
        tmp.seek(0)
        with tarfile.open(fileobj=tmp,mode="r|gz") as tar:
            for item in tar:
                if not item.isfile():
                    continue
                name = Path(item.name)
                if name.is_absolute() or ".." in name.parts:
                    raise ValueError(item.name)
                immutable(OUT / name, tar.extractfile(item).read())
    if state.get("stage") == "complete":
        decision=json.loads((OUT / "decision.json").read_text())
        assert sha256(OUT / "closed.jsonl")==decision["ledgerSHA256"]
        rows = [json.loads(line) for line in (OUT / "closed.jsonl").read_text().splitlines()]
        reconstructed = {(r["pair"],r["color"]):r for r in rows}
        for i in range(FAMILIES):
            for color in COLORS:
                verified = verify_origin(OUT / "lab-build", i, color, PLAN["auditDecisionSHA256"])
                if verified != reconstructed[i,color]:
                    raise ValueError(("Reconstructed local receipt mismatch",i,color))
        rebuilt = final(rows)
        if rebuilt != {k:decision[k] for k in rebuilt}:
            raise ValueError("Final paired grade differs")
        from observations import summarize
        observations=summarize(OUT/"lab-build")
        immutable(OUT/"descriptive-move-changes.json",json.dumps(observations,indent=2).encode())
        interpreter=HERE.parents[3]/"fog-of-war/.venv/bin/python"
        replay=subprocess.check_output([str(interpreter),"-B",HERE/"replay.py",OUT])
        immutable(OUT/"independent-referee-replay.json",replay)
        print("Verified all 64 origins and their terminal continuations.")


if __name__ == "__main__":
    main()
