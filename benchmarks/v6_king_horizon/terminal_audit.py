"""Inspect losing final decisions with privately reproducible pools below the probe cap."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_exchange_coverage.study import private_packet
from benchmarks.v6_king_horizon.fit import OUT,save,sha
from benchmarks.v6_king_horizon.private_audit import MATCH

def survey():
    report=json.loads((OUT/"linux-match-audit.json").read_bytes())
    rows=[]
    for arm in ("control","horizon"):
        for game in report[arm]["material"]:
            ending=game["ending"]
            if not ending or not ending["focalLost"]:
                continue
            folder=MATCH/"match"/game["id"]
            trace=list(map(json.loads,gzip.decompress((folder/(game["color"]+".jsonl.gz")).read_bytes()).splitlines()))
            frames=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))["frames"]
            ply=ending["ply"]
            last=trace[-1]
            row=dict(id=game["id"],arm=arm,move=ending["finalMove"],ply=ply)
            rows.append(row)
            if (last["decision"]!=(ply+1)//2 or last["decisionSource"]!="search" or
                any(r.get("empty") or r.get("overflowUpdates",0) for r in trace) or
                max(r.get("beliefPeak",0) for r in trace)>100000):
                row["status"]="outside exact reconstruction limits"
                continue
            packet=private_packet(frames,game["color"]=="white",ply+1)
            raw=subprocess.run([OUT/"replay-probe",game["color"]],input=packet,text=True,capture_output=True,timeout=180)
            if raw.returncode or not raw.stdout:
                row.update(status="failed reconstruction",error=raw.stderr[-400:])
                continue
            options={}
            for line in raw.stdout.splitlines():
                move,n,i,loss,win=line.split()
                assert int(n)==last["positions"]
                options[move]=dict(exposed=int(i),worlds=int(n),forecastLoss=float(loss),forecastWin=float(win))
            assert last["move"]==row["move"] and row["move"] in options
            row.update(status="exact",inputSHA256=hashlib.sha256(packet.encode()).hexdigest(),
                       policy=last["strategy"],options=options)
    save("terminal-private-audit.json",dict(probe=sha(OUT/"replay-probe"),cases=rows))
    print([(x["id"],x["options"][x["move"]],min(v["exposed"] for v in x["options"].values()))
            for x in rows if x["status"]=="exact"])

if __name__=="__main__":
    with compute_slot("Reconstruct the terminal private decisions with verifiable exact support"):
        survey()

