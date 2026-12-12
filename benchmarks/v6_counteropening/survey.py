"""Count concrete opening threats against the released v6, by defender's real seat."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot

PANELS=("sketch5-v6-phase-clock-50-2026-11-21-v1","sketch5-v6-phase-clock-matrix-2026-11-20-v1",
        "sketch5-v6-white-opening-replication-2026-11-21-v1","sketch5-v6-opening-posterior-2026-11-21-v1",
        "sketch5-v6-belief-parallel-playing-2026-11-21-v1","sketch5-v6-survival-replication-2026-11-20-v1",
        "sketch5-v6-misty-transfers-2026-11-20-v1","sketch5-v6-private-filter-matches-2026-11-20-v1")
BRAIN="/results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"

def read(p):return json.loads(p.read_bytes())

def main():
    out=ROOT/"results/local-v6-counteropening-survey-2026-11-21-v1"
    with compute_slot("Measure opening routes into hidden threats against submitted v6"):
        out.mkdir(exist_ok=False)
        games=[]
        for panel in PANELS:
            for receipt in sorted((ROOT/"results"/panel/"match").glob("*/receipt.json")):
                info=read(receipt)
                if info['clock']!=[180,2]:continue
                for i,argv in enumerate(info["commands"]):
                    if "--brain" not in argv or not argv[argv.index("--brain")+1].endswith(BRAIN):continue
                    if argv[argv.index("--role")+1]!="candidate" or argv[argv.index("--rounds")+1]!="0":continue
                    if not any(s.endswith("/benchmarks/v5_deadline_reserve/player.py") for s in argv):continue
                    path=receipt.parent/"replay.json.gz"
                    if not path.exists():continue
                    data=path.read_bytes()
                    g=json.loads(gzip.decompress(data))
                    m=[f["move"] for f in g["frames"][1:]]
                    if len(m)<2:continue
                    seed=int(argv[argv.index("--seed")+1])
                    games.append(dict(id=str(receipt.parent.relative_to(ROOT)),seat=["white","black"][i],seed=seed,
                        prefix=m[:10],plies=len(m),result=g["result"],failedSide=g.get("failedSide"),
                        replay=hashlib.sha256(data).hexdigest()))
        groups=defaultdict(list)
        for r in games:
            defender=r["seat"];m=r["prefix"]
            # Score is always from the attacker's side. These are descriptive
            # cohorts, selected on moves actually played, never intervention estimates.
            labels=["all"]
            if defender=="black":
                if m[0]=="c2c4":labels.append("1.c4")
                if m[0]=="c2c4" and m[2:3]==["d1a4"]:
                    labels.append("1.c4 2.Qa4")
                    labels.append("1.c4 2.Qa4 versus "+m[1])
            else:
                if m[1]=="c7c5":labels.append("1...c5")
                if m[1]=="c7c5" and m[3:4]==["d8a5"]:labels.append("1...c5 2...Qa5")
                if m[1]=="d7d5" and "d8d5" in m[3:6:2] and "d5a5" in m[5:8:2]:
                    labels.append("...d5 ...Qxd5 ...Qa5")
            for label in labels:groups[defender,label].append(r)
        summary={}
        for (defender,key),rows in groups.items():
            wins="1-0" if defender=="black" else "0-1"
            summary[defender+" "+key]=dict(games=len(rows),seeds=len({r["seed"] for r in rows}),attackerPoints=sum(
                1 if r['result']==wins else .5 if r['result']=="1/2-1/2" else 0 for r in rows),
                attackerWinsByPly8=sum(r['result']==wins and r['plies']<=8 and not r['failedSide'] for r in rows),
                defenderFirst=Counter(r["prefix"][int(defender=="black")] for r in rows))
        (out/"games.jsonl").write_text("".join(json.dumps(r)+"\n" for r in games))
        (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")

if __name__=="__main__":main()
