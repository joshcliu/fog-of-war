"""Audit switch frequency, color-paired scores and private positions from the finished run."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.checkpoint_rollouts.build import CONFIG
from benchmarks.checkpoint_rollouts.games import decision_auditor
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot

def main(version):
    assert version in ("rc1","rc2","risk")
    name = "sketch5-paired-rollouts-2026-11-14-"+version
    if version=="risk": name="sketch5-risk-rank-2026-11-14-rc1"
    base = ROOT/"results"/name
    plan = read(base/"protocol.json")
    gate = read(base/"gate.json")
    if version=="risk":
        from benchmarks.checkpoint_rollouts.games_risk import decision_auditor as checker, CONFIG as config
    elif version=="rc2":
        from benchmarks.checkpoint_rollouts.games_rc2 import decision_auditor as checker, CONFIG as config
    else:
        checker, config = decision_auditor, CONFIG
    check = checker(audit_decision, read(config))
    counts = Counter()
    points = defaultdict(lambda: defaultdict(dict))
    examples = []
    for game in plan["games"]:
        d = base/game["id"]/"game"
        s, audit = read(d/"summary.json"), read(d/"audit.json")
        assert audit["passed"] and not s["failure"]
        replay = read(d/"replay.json")
        side = game["color"]
        rows = [json.loads(line) for line in (d/"candidate.jsonl").read_text().splitlines()]
        assert len(replay["frames"]) == s["plies"]+1
        switches = []
        for row in rows:
            ply = row["ply"]
            before, after = replay["frames"][ply:ply+2]
            check(row, before[side], side)
            assert row["move"]==after["move"]
            note = row.get("riskRank" if version=="risk" else "rolloutChoice")
            if note and note["applied"]:
                guard = row["kingGuard"]
                switches.append(dict(ply=ply, original=note["original"], selected=row["move"],
                    privateView=before[side], privateHiddenSquares=before[side].count("?"),
                    currentWorlds=row["currentWorlds"], nativeRoots=len(row["roots"]),
                    sampleRisks=[guard["counts"][m] for m in (note["original"],row["move"])],
                    nativeValues=[guard["values"].get(m) for m in (note["original"],row["move"])],
                    pairs=note.get("pairs"), remainingPlies=s["plies"]-ply))
        assert len(switches)==audit["switches"]
        if game["stage"] != "population":
            continue
        for key in (("turns","opportunities","switches") if version=="risk" else ("turns","compared","pairs","switches")):
            counts[key]+=audit[key]
        counts["emergency"]+=sum(r["source"]=="emergency" for r in rows)
        counts["emptyBelief"]+=sum(r["currentWorlds"]==0 for r in rows)
        counts["gamesWithSwitch"]+=bool(switches)
        points[game["opponent"]][game["seed"]][side]=s["score"]
        if switches:
            ex=switches[-1]
            examples.append(dict(game=game["id"], opponent=game["opponent"], result=s["result"],
                reason=s["reason"], score=s["score"], switches=len(switches), side=side, lastSwitch=ex))
    by_opponent = {}
    for opponent, families in points.items():
        assert len(families)==12 and all(set(pair)=={"white","black"} for pair in families.values())
        pairs=[sum(pair.values()) for pair in families.values()]
        assert sum(pairs)==gate["results"][opponent]["points"]
        rng=random.Random(1141400001)
        scores=sorted(sum(rng.choices(pairs,k=12))/24 for _ in range(10000))
        by_opponent[opponent]=dict(**gate["results"][opponent],whitePoints=sum(f["white"] for f in families.values()),
            blackPoints=sum(f["black"] for f in families.values()),paired95=[scores[249],scores[9749]])
    assert all(counts[k]==v for k,v in gate["effects"].items())
    examples.sort(key=lambda r:(r["lastSwitch"]["remainingPlies"],r["game"]))
    selected=[next((r for r in examples if r["score"]==score),None) for score in (0,1)]
    result=dict(archiveSha256=plan["archiveSha256"], protocolSha256=sha(base/"protocol.json"), gate=gate["advanced"],
                byOpponent=by_opponent, totals=counts, examples=selected, allSwitchGames=examples)
    filename="risk-rank-rc1-independent-review.json" if version=="risk" else "paired-rollouts-"+version+"-independent-review.json"
    save(ROOT/"results"/filename, result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("allSwitchGames","examples")}))
    for r in selected:
        if r: print(json.dumps(r))

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--version",choices=("rc1","rc2","risk"),default="rc1")
    version=parser.parse_args().version
    with compute_slot("replay audit of paired-rollouts "+version):
        main(version)

