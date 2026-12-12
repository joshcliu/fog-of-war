"""Independent replay of final choices, both moves' immediate outcomes, and paired scores."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.checkpoint_rollouts import escape_policy
from benchmarks.checkpoint_rollouts.escape_policy import compare
from benchmarks.checkpoint_rollouts.verified_escape_policy import verified
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/sketch5-king-escape-2026-11-14-rc1.json"


def actual_end(board, reps, move):
    b=board.copy(stack=False)
    b.push_uci(move)
    counts=reps.copy()
    counts[position_key(b)]+=1
    return outcome(b,counts)


def losses_before_end(frames, ply):
    return len(frames)-1-ply


def review_prior():
    source=ROOT/"results/sketch5-risk-rank-2026-11-14-rc1"
    old=read(ROOT/"results/risk-rank-rc1-real-interventions.json")["cases"]
    rows=[]
    for case in (c for c in old if c["immediate"]=="avoided"):
        folder=source/case["game"]/"game"
        s=read(folder/"summary.json")
        frames=read(folder/"replay.json")["frames"]
        row,=[r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==case["ply"]]
        row=dict(row,move=case["original"])
        b=FowBoard()
        for frame in frames[1:case["ply"]+1]:
            b.push_uci(frame["move"])
        view=frames[case["ply"]][s["color"]]
        assert view==observation(b,b.turn)
        note=compare(row,view,{m.uci() for m in fow_moves(b)},b.turn,s["seed"],float("inf"))
        assert note and note["alternative"]==case["played"]
        rows.append(dict(**case,escape=note,pliesToActualLoss=losses_before_end(frames,case["ply"])))
    return rows


def review_screen(second=False, roster=False):
    if roster:
        path=ROOT/"benchmarks/plans/sketch5-verified-escape-roster-2026-11-14-rc2.json"
    else:
        path=(ROOT/"benchmarks/plans/sketch5-verified-escape-2026-11-14-rc2.json" if second else PLAN)
    plan=read(path)
    base=ROOT/plan["output"]
    gate=read(base/"gate.json")
    assert read(base/"protocol.json")==plan
    results=defaultdict(dict)
    events=[]
    losses=[]
    reasons=Counter()
    for g in plan["games"]:
        d=base/g["id"]/"game"
        s=read(d/"summary.json")
        assert read(d/"audit.json")["passed"] and all(g[k]==s[k] for k in g) and not s["failure"]
        replay=read(d/"replay.json")
        rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        frames=replay["frames"]
        b=FowBoard()
        reps=Counter({position_key(b):1})
        for ply,frame in enumerate(frames[1:]):
            assert outcome(b,reps) is None
            menu={m.uci() for m in fow_moves(b)}
            assert frame["move"] in menu and frames[ply][g["color"]]==observation(b,g["color"]=="white")
            row=rows.get(ply)
            if row:
                assert row["move"]==frame["move"]
                trace=row.get("kingEscape")
                if g["stage"]=="population" and s["score"]==0 and ply+1==s["plies"]:
                    guard=row.get("kingGuard") or {}
                    safe=[m for m in sorted(menu) if actual_end(b,reps,m)!=(s["result"],"King capturable")]
                    after=b.copy(stack=False)
                    after.push_uci(row["move"])
                    attackers=list(after.attackers(after.turn,after.king(b.turn)))
                    losses.append(dict(game=g["id"],ply=ply,move=row["move"],source=row["source"],
                                       worlds=row["currentWorlds"], roots=len(set(row["roots"])),escapes=safe,
                                       danger=guard.get("counts",{}).get(row["move"]),
                                       trace=trace,attackerWasHidden=any(frames[ply][g["color"]][sq]=="?" for sq in attackers)))
                if trace:
                    args=(dict(row,move=trace["original"]),frames[ply][g["color"]],menu,b.turn,g["seed"],float("inf"))
                    note=verified(*args,escape_policy) if second else compare(*args)
                    assert note and note["alternative"]==trace["alternative"] and note["pairedRoots"]>=trace["pairedRoots"]
                    if note["pairedRoots"]==trace["pairedRoots"]:
                        assert note["survival"]==trace["survival"]
                        if not second or note["verifiedRoots"]==trace["verifiedRoots"]:
                            assert note["recommended"]==trace["recommended"]
                    if second:
                        assert note["validationGains"][:trace["verifiedRoots"]]==trace["validationGains"]
                    actual=[actual_end(b,reps,move) for move in (trace["original"],trace["alternative"])]
                    lost=[bool(end and end[1]=="King capturable") for end in actual]
                    events.append(dict(game=g["id"],stage=g["stage"],opponent=g["opponent"],ply=ply,score=s["score"],
                                    pairedRoots=trace["pairedRoots"],available=note["pairedRoots"],applied=trace["applied"],
                                    original=trace["original"],alternative=trace["alternative"],exposed=lost,
                                    survival=trace["survival"], verifiedRoots=trace.get("verifiedRoots"),
                                    pliesUntilFinish=losses_before_end(frames,ply)))
            b.push_uci(frame["move"])
            reps[position_key(b)]+=1
        assert tuple(outcome(b,reps))==(s["result"],s["reason"])
        if g["stage"]=="population":
            results[g["opponent"]].setdefault(g["seed"],{})[g["color"]]=s["score"]
            reasons[s["reason"]]+=1
    estimates={}
    rng=random.Random(114230001)
    for op,families in results.items():
        assert len(families)==12 and all(set(x)=={"black","white"} for x in families.values())
        pairs=[sum(x.values())/2 for x in families.values()]
        boot=sorted(sum(rng.choices(pairs,k=12))/12 for _ in range(10000))
        assert 2*sum(pairs)==gate["results"][op]["points"]
        estimates[op]=dict(points=2*sum(pairs),pairedFractionCI=[boot[249],boot[9749]])
    return dict(results=estimates, terminalReasons=dict(reasons), decisions=events,losses=losses,gameCount=len(plan["games"]),
                packageSha256=sha(ROOT/("dist/fogitos-king-escape-verified-rc2.zip" if second else
                                        "dist/fogitos-king-escape-rc1.zip")), protocolSha256=sha(path))


if __name__=="__main__":
    stage=sys.argv[1]
    assert stage in ("prior","screen","verified","roster")
    with compute_slot("independent king escape audit "+stage):
        result=review_prior() if stage=="prior" else review_screen(stage in ("verified","roster"),stage=="roster")
        dest="results/king-escape-verified-rc2-screen-audit.json" if stage=="verified" else "results/king-escape-rc1-"+stage+"-audit.json"
        if stage=="roster":
            dest="results/king-escape-verified-rc2-roster-audit.json"
        save(ROOT/dest,result)
        print(json.dumps(result if stage=="prior" else result["results"]))
