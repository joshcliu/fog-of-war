"""Minimum bank needed to pay the observed rest of each game after own move 50."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save


def main():
    sources=[("sketch5-v7-opening-credit-field-2026-11-22-v1","ordinary"),
             ("sketch5-v6-tactical-sampler-200-2026-11-21-v1","tactical")]
    panels=defaultdict(list)
    inputs={}
    for name, arm in sources:
        folder=ROOT/"results"/name
        inputs[name]=hash_file(folder/"match-roster.json")
        for spec in read(folder/"match-roster.json"):
            if spec["arm"]!=arm:
                continue
            path=folder/"match"/spec["id"]/"replay.json.gz"
            with gzip.open(path,"rt") as stream:
                replay=json.load(stream)
            assert replay["id"]==spec["id"] and replay["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
            assert not replay.get("failedSide")
            side=int(spec["color"]=="black")
            frames=replay["frames"]
            moves=frames[side+1::2]
            row=dict(game=spec["id"],ownMoves=len(moves),replay=hash_file(path))
            panels["v6" if arm=="tactical" else spec["opponent"]].append(row)
            remaining=moves[50:]
            if not remaining:
                continue
            bank50=moves[49]["clocks"][side]
            cumulative=0.
            required=0.
            for f in remaining:
                before=frames[f["ply"]-1]["clocks"][side]
                cost=before+2-f["clocks"][side]
                required=max(required,cumulative+cost)
                cumulative+=cost-2
                assert abs(bank50-cumulative-f["clocks"][side])<.00001
            row.update(actualBank=bank50,needed=required,latestActualBank=moves[-1]["clocks"][side])
    summary={}
    for opponent, rows in sorted(panels.items()):
        tails=[r for r in rows if "needed" in r]
        summary[opponent]=dict(games=len(rows),reachedNextTurn=len(tails),
              medianActual=median(r["actualBank"] for r in tails) if tails else None,
              medianNeeded=median(r["needed"] for r in tails) if tails else None,
              affordable={str(b):sum(r["needed"]<=b for r in tails) for b in (12,20,30,45,60)})
    dest=ROOT/"results/local-v7-bank-after50-replay-audit-2026-11-22-v1.json"
    result=dict(sources=inputs,panels=dict(panels),summary=summary,cut="After 50 accepted own moves, before any time charged to move 51. Require at least one more own accepted move. Preserve every recorded future charge and increment. Ignore possible changes of play, deadlines and search work. No scoring or policy fitting.")
    if dest.exists():
        assert read(dest)==result
    else:
        save(dest,result)
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("Audit actual later costs from completed frozen-v7 games"):
        main()
