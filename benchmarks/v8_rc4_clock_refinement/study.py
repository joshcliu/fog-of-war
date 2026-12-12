"""An RC4 solver-only continuation on the ordinary tree, compared on identical starts."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_rc4_clock_refinement import build
from benchmarks.v8_wide_checkpoint import study as rc4

field,base,grid=rc4.field,rc4.base,rc4.grid


def command(p,s,side,out,dest):
    focal=side==s["color"]
    active=focal and s["arm"]=="refined"
    args=base.command(p,dict(s,arm="combined"),side,out,dest)
    if active:
        old=str(base.paths(p)/"combined")
        args=[a.replace(old,str(base.paths(p)/"refined")) for a in args]
        assert any(str(base.paths(p)/"refined") in a for a in args)
    return ["env",build.FLAG+"="+str(int(active)),*args]


def play(p,dest):
    grid.ready(p,dest)
    with patch.object(field,"command",command):
        field.play(p,dest)
    row=field.read(dest/"audited.json")
    counts=Counter()
    for side in field.SIDES:
        path=dest/(side+".jsonl.gz")
        if not path.exists():
            assert row["forfeit"]
            continue
        focal=side==row["color"]
        active=focal and row["arm"]=="refined"
        with gzip.open(path,"rt") as stream:
            for t in map(json.loads,stream):
                if t["decisionSource"]!="search":
                    if focal and t["decisionSource"]!="prefix":
                        counts["fallbackTurns"]+=1
                    continue
                assert bool(t.get("combinedBelief"))==focal and ("extraUpdates" in t)==active
                if not focal:continue
                assert t["rootTarget"]==256 and t["extraRootBudget"]==0 and t["growthMode"]=="joint"
                assert ("sightCalls" in t)==(side=="white")
                counts["searches"]+=1
                for k in ("iterations","expansions","growthNodes","searchSeconds","rootWorlds","sightDirected"):
                    counts[k]+=t.get(k,0)
                counts["met61000"]+=t["iterations"]>=61000
                if active:
                    ordinary,extra=t["ordinaryUpdates"],t["extraUpdates"]
                    assert t["iterations"]==ordinary+extra and extra>=0
                    assert 0<=t["topupBudget"]<=4 and (not extra or t["topupBudget"]>0)
                    changed=t["choice"]!=t["ordinaryChoice"]
                    assert not changed or extra
                    counts.update(extraUpdates=extra,extraSeconds=t["topupSeconds"],ordinaryUpdates=ordinary,
                                  activeTurns=int(extra>0),changed=int(changed),interrupted=int(t["topupInterrupted"]),
                                  liftedToTarget=int(ordinary<61000<=t["iterations"]))
    row["work"]=dict(counts)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (not row["plies"] or 'startup' in row["reason"].lower()):
        field.save(ROOT/p["output"]/"startup-failures"/(row["id"]+".json"),row)


if __name__=="__main__":
    from benchmarks.v8_rc4_solver_updates import study as runner
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]),patch.object(runner,"build",build),patch.object(runner,"__file__",__file__):
                runner.run(plan,path)
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=2:
                raise RuntimeError("Repeated startup failures")
            play(plan,Path(sys.argv[2]))
