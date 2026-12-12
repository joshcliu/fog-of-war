"""Recount the replication from referee replays and independently check seat receipts."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

SIDES = ("white", "black")


def review(study):
    protocol = json.loads((study/"protocol.json").read_bytes())
    summary = json.loads((study/"summary.json").read_bytes())
    fixtures = json.loads((study/"fixtures.json").read_bytes())
    assert len(fixtures) == len({f["id"] for f in fixtures}) == 4*2*protocol["pairs"]
    games = []
    for fixture in fixtures:
        dest = study/"match"/fixture["id"]
        receipt = json.loads((dest/"receipt.json").read_bytes())
        actor = fixture["color"]
        seat = SIDES.index(actor)
        assert receipt["roles"][seat] == fixture["arm"] and receipt["clock"] == [180,2]
        for i, argv in enumerate(receipt["commands"]):
            assert int(argv[argv.index("--seed")+1]) == fixture[SIDES[i]+"Seed"]
            binary = protocol["candidateDirectory"]+"/brain" if i == seat else protocol["reserveBrain"]
            assert argv[argv.index("--brain")+1].endswith("/"+binary)
        with gzip.open(dest/"replay.json.gz","rt") as f:
            replay = json.load(f)
        assert [replay["white"],replay["black"]] == receipt["roles"]
        frames = replay["frames"]
        actions = [frame["move"] for frame in frames[1+seat::2]]
        logfile = dest/(actor+".jsonl.gz")
        turns = []
        if logfile.exists():
            with gzip.open(logfile,"rt") as f:
                turns = [json.loads(line) for line in f][:len(actions)]
        assert [r["move"] for r in turns] == actions[:len(turns)] and len(actions)-len(turns)<=1
        assert replay["result"] in ("1-0","0-1","1/2-1/2")
        points = .5 if replay["result"] == "1/2-1/2" else float(replay["result"] == ("1-0","0-1")[seat])
        score = json.loads((dest/"score.json").read_bytes())
        assert score["points"] == points and score["failedSide"] == replay.get("failedSide")
        pending = [r["decision"] for r in turns if r["decisionSource"] == "beliefPending"]
        final_source = turns[-1]["decisionSource"] if turns and len(turns)==len(actions) else None
        games.append(dict(arm=fixture["arm"],seed=fixture["seed"],points=points,moves=len(actions),
            unknown=len(actions)-len(turns),pending=len(pending),
            caughtUp=bool(pending and any(r["decision"]>pending[0] and r["decisionSource"]=="search" for r in turns)),
            lastPendingLoss=points==0 and replay["reason"]=="King capturable" and final_source=="beliefPending",
            below20=min(fr["clocks"][seat] for fr in frames)<20,minBank=min(fr["clocks"][seat] for fr in frames),
            failedSide=replay.get("failedSide")))
    cells = {}
    for arm in protocol["arms"]:
        cell = [g for g in games if g["arm"]==arm]
        panel = summary["panels"][arm]
        assert [sum(g["points"]==score for g in cell) for score in (1,.5,0)] == panel["wdl"]
        assert sum(g["points"] for g in cell)==panel["points"]
        assert sum(bool(g["failedSide"]) for g in cell)==panel["forfeits"]
        cells[arm] = dict(games=len(cell),points=panel["points"],
            moves=sum(g["moves"] for g in cell),missingTraceMoves=sum(g["unknown"] for g in cell),
            unfinishedBeliefMoves=sum(g["pending"] for g in cell),gamesWithUnfinishedBelief=sum(bool(g["pending"]) for g in cell),
            gamesWithCatchup=sum(g["caughtUp"] for g in cell),terminalPendingLosses=sum(g["lastPendingLoss"] for g in cell),
            gamesBelow20=sum(g["below20"] for g in cell),medianMinimumBank=median(g["minBank"] for g in cell))
    control_pairs = Counter()
    for game in games:
        if game["arm"] == "control":
            control_pairs[game["seed"]] += game["points"]
    pair_scores = {str(k):v for k,v in sorted(Counter(control_pairs.values()).items())}
    return dict(recounted=len(games),cells=cells,controlPointsPerTwoGames=pair_scores)


if __name__ == "__main__":
    study = Path(sys.argv[1])
    report = review(study)
    (study/"replay-audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
