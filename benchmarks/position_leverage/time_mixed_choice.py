"""Replay the exact selected decision, or one preregistered negative per non-trigger game."""
from pathlib import Path
from statistics import median
from time import monotonic
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.position_leverage.anytime_mix import select
from benchmarks.position_leverage.hidden_defenses import offers


def samples(roster, positives):
    for spec in roster["games"]:
        if spec["stage"]!="population":
            continue
        game=spec["id"]
        folder=ROOT/roster["output"]/game/"game"
        frames=read(folder/"replay.json")["frames"]
        decisions={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        side=spec["color"]
        stream=Stream(side)
        selected=positives.get(game)
        for f in frames[:-1]:
            ply=f["ply"]
            info=stream.observe(f[side],f["clocks"][int(side=="black")])
            if info is None:
                continue
            row=decisions[ply]
            stream.record(row["move"])
            if selected and ply!=selected["ply"]:
                continue
            if not selected and (not 4<=len(row["roots"])<=32 or not offers(row)):
                continue
            yield game,info,row,tuple(selected["actions"]) if selected else None
            break


def main(planfile):
    plan=read(planfile)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    for k,v in plan["pins"].items():
        assert sha(ROOT/k)==v,k
    source=read(ROOT/plan["diagnostic"]/"protocol.json")
    for k,v in source["pins"].items():
        assert sha(ROOT/k)==v,k
    save(out/"protocol.json",plan)
    selected=read(ROOT/plan["diagnostic"]/"private.json")
    rows=[]
    for path in source["sources"]:
        roster=read(ROOT/path)
        positives={v["game"]:v for v in selected[roster["id"]]}
        for game,info,row,expected in samples(roster,positives):
            args=(row,info["view"],info["legal"])
            start=monotonic()
            chosen,reason=select(*args,start+.05)
            elapsed=monotonic()-start
            reference,_=select(*args,float("inf"))
            assert expected==reference
            assert select(*args,monotonic()-1)[0] is None
            assert chosen is None or chosen==reference
            rows.append(dict(game=game,ply=row["ply"],expected=expected,chosen=chosen,reason=reason,seconds=elapsed))
    save(out/"rows.json",rows)
    durations=sorted(r["seconds"] for r in rows)
    positive=sum(r["expected"] is not None for r in rows)
    actual=sum(r["chosen"] is not None for r in rows)
    expired=sum(r["reason"]=="deadline" for r in rows)
    report=dict(timed=len(rows),exhaustivePositive=positive,certifiedWithinBudget=actual,deadlineAbstentions=expired,
                medianMs=1000*median(durations),p95Ms=1000*durations[int(.95*(len(rows)-1))],
                maximumMs=1000*durations[-1],wrongMoves=0,
                passed=positive==16 and actual>=12 and durations[-1]<=.060)
    save(out/"result.json",report)
    print(report)


if __name__=="__main__":
    with compute_slot("time the short-circuit mixed-attack detector on real private search inputs"):
        main(Path(sys.argv[1]))
