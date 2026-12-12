"""Read the existing controller and fetch immutable completed audit receipts."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"protocol.json").read_text())
OUT=HERE.parents[2]/"results/arena-route"/PLAN["id"]
REMOTE=HERE.parent/"tools/remote.py"


def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open("xb") as out:out.write(data)
    except FileExistsError:
        if path.read_bytes()!=data:raise ValueError(("Conflicting local receipt",path))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",action="store_true")
    args=parser.parse_args()
    receipt=json.loads((OUT/"dispatch.json").read_text())
    directory=shlex.quote(receipt["remote"])
    probe='''
import base64, hashlib, json
from pathlib import Path
p=Path(".")
s=json.loads((p/"progress.json").read_text()) if (p/"progress.json").exists() else {}
err=(p/"error.json").read_text() if (p/"error.json").exists() else None
f=p/"field/verified.jsonl"
rows=[json.loads(line) for line in f.read_bytes().splitlines()] if f.is_file() else []
sealed={name:base64.b64encode((p/name).read_bytes()).decode() for name in ["started.json","qualified.json","safety.json"] if (p/name).exists()}
print(json.dumps({"progress":s,"error":err,"verified":len(rows),"sealed":sealed,
 "eligibleGames":sum(r["audit"]["first"] is not None for r in rows),
 "firstMismatch":sum(bool((r["audit"]["first"] or {}).get("pairedMismatch")) for r in rows),
 "everMismatch":sum(r["audit"]["mismatchTurns"]>0 for r in rows)}))
'''
    raw=subprocess.check_output(["python3",REMOTE,"--stdin","cd "+directory+" && python3 -"],input=probe,text=True)
    status=json.loads(raw)
    for name, encoded in status.pop("sealed").items():
        save(OUT/name,base64.b64decode(encoded,validate=True))
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    save(OUT/("snapshot-"+stamp+".json"),json.dumps(status,indent=2).encode())
    progress=status["progress"]
    print(json.dumps({**status,"progress":{k:v for k,v in progress.items() if k!="lanes"},
                      "leasedLanes":len(progress.get("lanes",[]))}))
    if not args.archive:return
    if progress.get("stage")!="complete" and not status["error"]:raise RuntimeError("Controller still active")
    archive='''
import base64, hashlib, json
from pathlib import Path
p=Path(".")
files=["sources.sha256","started.json","qualified.json","safety.json","decision.json","error.json","progress.json","field/verified.jsonl","safety/verified.jsonl"]
out={}
for f in files:
 if not (p/f).exists():continue
 raw=(p/f).read_bytes()
 out[f]=[hashlib.sha256(raw).hexdigest(),base64.b64encode(raw).decode()]
print(json.dumps(out))
'''
    sealed=json.loads(subprocess.check_output(["python3",REMOTE,"--stdin","cd "+directory+" && python3 -"],input=archive,text=True))
    for name,(digest,encoded) in sealed.items():
        raw=base64.b64decode(encoded,validate=True)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError(("Receipt hash",name))
        save(OUT/name,raw)
    if "decision.json" in sealed:
        from audit_score import grade
        dec=json.loads((OUT/"decision.json").read_text())
        ledger=(OUT/"field/verified.jsonl").read_bytes()
        assert hashlib.sha256(ledger).hexdigest()==dec["ledgerSHA256"]
        calculated=grade([json.loads(line) for line in ledger.splitlines()],64)
        assert json.loads(json.dumps(calculated))=={k:dec[k] for k in calculated}
        print(json.dumps({"passed":dec["passed"],"total":dec["total"],"openingPaired95":dec["openingPaired95"]}))

if __name__=="__main__":main()
