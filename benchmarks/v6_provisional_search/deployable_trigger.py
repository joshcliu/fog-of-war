"""Distinguish the bot's private trigger from the lab's ability to clone its opponent."""
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.admission import trace
from benchmarks.v6_provisional_search.enrollment_review import FROZEN, read, sha

PANEL = ROOT / "results/sketch5-v6-king-horizon-2026-11-21-v1"
DESIGN = Path(__file__).with_name("live_fork_design.json")
DEST = ROOT / "results/local-v6-helper-private-trigger-2026-11-21-v1.json"


def eligible(previous, bank, rule):
    return (bank <= rule["bankAtMostSeconds"] and
            previous.get("decisionSource") == rule["previousFocalDecision"] and
            previous.get("positions", 0) >= rule["previousFocalPositionsAtLeast"] and
            previous.get("backlog") == rule["previousFocalBacklog"])


def game_record(spec, rule):
    folder = PANEL/"match"/spec["id"]
    focal = "black" if spec["color"]=="white" else "white"
    idx = int(focal=="black")
    cmd = read(folder/"receipt.json")["commands"][idx]
    assert cmd[cmd.index("--brain")+1].endswith("/"+FROZEN)
    frames = json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))["frames"]
    own, opponent = trace(folder,focal), trace(folder,spec["color"])
    turns = (len(frames)-idx)//2
    assert set(range(1,turns+1)) - own.keys() <= {turns}
    starts = []
    for t in range(2,turns+1):
        bank = frames[2*(t-1)+idx]["clocks"][idx]
        if eligible(own.get(t-1,{}),bank,rule):
            cloneable = opponent.get(t-1+idx,{}).get("backlog")==0
            starts.append((t, cloneable))
    return dict(id=spec["id"], seed=spec["seed"], side=focal, points=1-read(folder/"score.json")["points"],
                private=next((t for t,_ in starts),None),
                laboratory=next((t for t,ok in starts if ok),None),
                deadline=[t for t,r in sorted(own.items()) if r["decisionSource"]=="deadline"],
                missingFinal=turns>0 and turns not in own)


def main():
    roster = read(PANEL/"match-fixtures.json")
    rule = read(DESIGN)["enrollment"]
    rows = [game_record(spec,rule) for spec in roster]
    assert len(rows)==len({r["id"] for r in rows})==100 and len({r["seed"] for r in rows})==25
    summary = dict(games=len(rows), families=len({r["seed"] for r in rows}),
                   deadlines=sum(bool(r["deadline"]) for r in rows), missingFinal=sum(r["missingFinal"] for r in rows),
                   privateEarlier=sum(r["private"] is not None and r["laboratory"]!=r["private"] for r in rows))
    for key in ("private","laboratory"):
        caught = [r for r in rows if r[key] is not None and r["deadline"] and r[key]<=r["deadline"][0]]
        summary[key] = dict(eligible=sum(r[key] is not None for r in rows), caughtFirst=len(caught),
                            caughtFamilies=len({r["seed"] for r in caught}),
                            potentialPoints=sum(1-r["points"] for r in caught),
                            outcomes=dict(Counter(r["points"] for r in caught)))
    body = dict(summary=summary, roster=sha(PANEL/"match-fixtures.json"), rule=sha(DESIGN), source=sha(Path(__file__)),
                frozen=sha(ROOT/FROZEN), records=rows)
    with DEST.open("x") as out:
        json.dump(body,out,indent=2)
        out.write("\n")
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("Audit deployable private trigger on archived horizon games"):
        main()
