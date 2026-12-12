"""Validate the opening checkpoint's exact observation, interventions and whole-game outcomes."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.checkpoint_rollouts.before_fog_policy import pick
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def main():
    protocol=ROOT/"benchmarks/plans/sketch5-before-fog-opening-2026-11-14-rc1.json"
    p=read(protocol)
    out=ROOT/p["output"]
    table=read(ROOT/"results/local-before-fog-opening-table.json")
    assert read(out/"protocol.json")==p
    gate=read(out/"gate.json")
    events=[]
    results=defaultdict(lambda:defaultdict(dict))
    for g in p["games"]:
        d=out/g["id"]/"game"
        assert read(d/"audit.json")["passed"]
        s=read(d/"summary.json")
        assert not s["failure"] and all(s[k]==v for k,v in g.items())
        frames=read(d/"replay.json")["frames"]
        b=FowBoard()
        reps=Counter({position_key(b):1})
        rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        for i,frame in enumerate(frames[1:]):
            assert outcome(b,reps) is None and frame["move"] in {m.uci() for m in fow_moves(b)}
            if i in rows:
                r=rows[i]
                assert r["move"]==frame["move"]
                t=r.get("beforeFog") or {}
                orig=t.get("original",r["move"])
                view=frames[i][g["color"]]
                assert view==observation(b,b.turn)
                expected=pick(dict(r,move=orig),view,{m.uci() for m in fow_moves(b)},table)
                if expected:
                    assert all(t[k]==v for k,v in expected.items() if k!="applied")
                    assert r["move"]==(t["alternative"] if t["applied"] else orig)
                    events.append(dict(game=g["id"],stage=g["stage"],opponent=g["opponent"],ply=i,
                                       score=s["score"],plies=s["plies"],**t))
                else:
                    assert not t
            b.push_uci(frame["move"])
            reps[position_key(b)]+=1
        assert outcome(b,reps)==(s["result"],s["reason"])
        if g["stage"]=="population":
            results[g["opponent"]][g["seed"]][g["color"]]=s["score"]
    rng=random.Random(114320001)
    summary={}
    for op,groups in results.items():
        assert len(groups)==12 and all(set(g)=={"white","black"} for g in groups.values())
        pairs=[sum(g.values())/2 for g in groups.values()]
        draws=sorted(sum(rng.choices(pairs,k=len(pairs)))/len(pairs) for _ in range(10000))
        assert gate["results"][op]["points"]==2*sum(pairs)
        subset=[r for r in events if r["stage"]=="population" and r["opponent"]==op and r["applied"]]
        summary[op]=dict(**gate["results"][op],paired95=[draws[249],draws[9749]],switches=len(subset),
                         affectedGamePoints=sum(r["score"] for r in subset))
    report=dict(results=summary,events=events,protocolSha=sha(protocol),gameCount=len(p["games"]),
                archiveSha=sha(ROOT/"dist/fogitos-before-fog-opening-rc1.zip"))
    save(ROOT/"results/before-fog-opening-rc1-game-audit.json",report)
    print(json.dumps(summary))

if __name__=="__main__":
    with compute_slot("audit every turn of the fresh before-fog opening study"):
        main()
