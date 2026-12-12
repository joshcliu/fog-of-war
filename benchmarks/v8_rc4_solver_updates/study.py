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
from benchmarks.v8_rc4_solver_updates import build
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
                    assert t["iterations"]==ordinary+extra and 0<=extra<=max(0,61000-ordinary)
                    assert 0<=t["topupBudget"]<=4 and (not extra or t["topupBudget"]>0)
                    changed=t["choice"]!=t["ordinaryChoice"]
                    assert not changed or extra
                    counts.update(extraUpdates=extra,extraSeconds=t["topupSeconds"],ordinaryUpdates=ordinary,
                                  activeTurns=int(extra>0),changed=int(changed),
                                  liftedToTarget=int(ordinary<61000<=t["iterations"]))
    row["work"]=dict(counts)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (not row["plies"] or 'startup' in row["reason"].lower()):
        field.save(ROOT/p["output"]/"startup-failures"/(row["id"]+".json"),row)


def summary(p,rows,stage):
    scores,pairs=base.scores(p,rows)
    clean=not any(r["forfeit"] for r in rows)
    work=scores["refined-v7"]["work"]
    used=all(any(r["color"]==s and r["arm"]=="refined" and r["work"].get("extraUpdates",0)>0 for r in rows)
             for s in field.SIDES)
    result=dict(scores=scores,usedBothColors=used,clean=clean)
    if stage=="smoke":
        return result | dict(passed=clean and used)
    seeds=sorted({r["seed"] for r in rows})
    cells={(r["seed"],r["arm"],r["color"]):r for r in rows}
    assert len(seeds)==100 and len(cells)==len(rows)==400
    blocks=[[],[]]
    for seed in seeds:
        a=[cells[seed,"refined",s] for s in field.SIDES]
        b=[cells[seed,"ordinary",s] for s in field.SIDES]
        for left,right in zip(a,b):
            assert all(left[k]==right[k] for k in ("opening","whiteSeed","blackSeed","opponent","color"))
        blocks[int(bool(a[0]["opening"]))].append(sum(x["points"]-y["points"] for x,y in zip(a,b))/2)
    rng=random.Random(p["bootstrapSeed"])
    assert all(len(group)==50 for group in blocks)
    draws=sorted(sum(sum(rng.choices(group,k=50)) for group in blocks)/100 for _ in range(20000))
    gain=sum(map(sum,blocks))/100
    lower,upper=draws[499],draws[19499]
    old=scores["ordinary-v7"]["work"]
    extraMean=work["iterations"]/work["searches"]-old["iterations"]/old["searches"]
    return result | dict(pairedGain=gain,paired95=[lower,upper],extraMeanUpdates=extraMean,
                         passed=clean and used and extraMean>0 and scores["refined-v7"]["points"]>=120
                         and scores["refined-v7"]["score95"][0]>.5 and lower>0)


def run(p,path):
    assert p["clock"]==[180,2] and p["opponents"]==["v7"]
    for name,h in (p["remoteHashes"]|p["hashes"]).items():
        assert grid.engine.digest(ROOT/name)==h,name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    field.save(out/"protocol.json",p)
    build.build(p,out)
    lanes=base.setup_lanes(p,out,path)
    (out/"slots").mkdir()
    (out/"slots"/"0").touch()
    (out/"startup-failures").mkdir()
    result={}
    for stage in ("smoke","direct"):
        roster=list(base.specs(p,stage))
        with patch.object(field.jobs,"__file__",__file__):
            rows=field.jobs.execute(p,path,stage,roster,lanes)
        expected={s["id"]:s for s in roster}
        assert len(rows)==len(expected)==(4 if stage=="smoke" else 400)
        assert {r["id"] for r in rows}==expected.keys()
        assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
        result[stage]=summary(p,rows,stage)
        field.save(out/(stage+"-summary.json"), result[stage])
        if not result[stage]["passed"]:break
    field.save(out/"startup-audit.json",grid.audit_starts(sorted(out.glob("*/*/startup.jsonl")),1))
    manifest=base.paths(p)/"refined"/"SHA256SUMS"
    assert grid.engine.digest(manifest)==field.read(out/"build.json")["manifest"]
    field.save(out/"result.json",result)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]):
                run(plan,path)
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=2:
                raise RuntimeError("Repeated startup failures")
            play(plan,Path(sys.argv[2]))
