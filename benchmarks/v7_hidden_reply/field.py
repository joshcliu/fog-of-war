"""Four matched policies in the existing audited 180+2 field harness."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_hidden_mobility import field
from benchmarks.v7_hidden_reply.build import build, MOBILITY

original_command = field.command


def fixtures(p,stage):
    for s in BASE_FIXTURES(p,stage):
        if s["arm"]=="ordinary":
            yield dict(s,variant="ordinary")
        else:
            for variant in p["variants"][1:]:
                yield dict(s,id=s["id"].replace("-challenger-",f"-{variant}-"),variant=variant)


BASE_FIXTURES = field.fixture


def command(p,s,side,out,dest):
    if side!=s["color"] or s["variant"]=="ordinary":
        return original_command(p,s,side,out,dest)
    brain=MOBILITY/"brain" if s["variant"]=="mobility" else out/"brain"
    argv=field.jobs.actor(p,dest/(side+".jsonl"),s[side+"Seed"],brain,tactical=True)
    if s["variant"] in ("mobility","combined"):
        argv.insert(1,"FOGITOS_HIDDEN_MOBILITY=1")
    if s["variant"] in ("threat","combined"):
        argv.insert(1,"FOGITOS_HIDDEN_REPLY=1")
    return argv+["--laboratory"]


def play(p,dest):
    with patch.object(field,"command",command):
        field.play(p,dest)
    row=field.read(dest/"audited.json")
    side=row["color"]
    with gzip.open(dest/(side+".jsonl.gz"),"rt") as f:
        turns=[json.loads(line) for line in f]
    start=len(row["opening"])//2
    turns=turns[start:start+row["seats"][side]["turns"]]
    def count(flag):
        return sum(bool(t.get(flag)) for t in turns)
    stats=row["seats"][side]
    switches=count("hiddenReplySwitch")
    assert switches<=count("hiddenReplyCompared")<=count("hiddenReplyAttempt")
    assert not count("hiddenReplyAttempt") or row["variant"] in ("combined","threat")
    assert not stats["compared"] or row["variant"] in ("mobility","combined")
    stats.update(mobilitySwitches=stats["switches"],threatSwitches=switches,
                 attempts=count("hiddenReplyAttempt"),panels=count("hiddenReplyCompared"),
                 expired=count("hiddenReplyExpired"),switches=sum(bool(t.get("mobilitySwitch") or
                 t.get("hiddenReplySwitch")) for t in turns))
    with gzip.open(dest/"replay.json.gz","rt") as f:
        game=json.load(f)
    frames=game["frames"]
    evidence=[]
    for i,t in enumerate(turns,start):
        if not t.get("hiddenReplySwitch"): continue
        ply=2*i+(side=="black")+1
        assert frames[ply]["move"]==t["move"]
        actual_reply=frames[ply+1]["move"] if ply+1<len(frames) else None
        evidence.append(dict(ply=ply,move=t["move"],parent=t["hiddenReplyOriginal"],
            predicted=t["hiddenReplyPredicted"],reply=actual_reply,gain=t["hiddenReplyChosenMass"]-t["hiddenReplyBaseMass"],
            terminalOnReply=bool(actual_reply and ply+1==len(frames)-1 and row["points"]==1 and
                                 row["forfeit"] is None and "king" in row["reason"].lower())))
    row["decisions"]=evidence
    field.save(dest/"audited.json",row)


def summarize(p,stage,rows):
    expected={s["id"]:s for s in fixtures(p,stage)}
    assert len(rows)==len(expected)==len({r["id"] for r in rows})
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    variants=p["variants"]
    table={(r["seed"],r["opponent"],r["color"],r["variant"]):r for r in rows}
    rng=random.Random(p["bootstrapSeed"])
    draws=[[rng.randrange(len(seeds)) for _ in seeds] for _ in range(10000)] if len(seeds)>1 else [[0]]
    def interval(x):
        d=sorted(sum(x[i] for i in idx)/len(idx) for idx in draws)
        return [d[int(.025*(len(d)-1))],d[int(.975*(len(d)-1))]]
    groups={r:[r] for r in p["opponents"]}
    groups.update(field=p["opponents"],obscuro=["v7","v6"],other=["misty","greedy"])
    panels={}
    for group,rivals in groups.items():
        def rates(variant):
            return [mean(table[seed,r,s,variant]["points"] for r in rivals for s in field.SIDES) for seed in seeds]
        rate={v:rates(v) for v in variants}
        def contrast(values):
            return dict(delta=mean(values),paired95=interval(values))
        gains={}
        for v,b in (("combined","ordinary"),("combined","mobility"),("combined","threat"),
                    ("threat","ordinary"),("mobility","ordinary")):
            gains[v+"-"+b]=contrast([x-y for x,y in zip(rate[v],rate[b])])
        gains["interaction"]=contrast([c-m-t+o for c,m,t,o in zip(rate["combined"],rate["mobility"],
                                                             rate["threat"],rate["ordinary"])])
        panels[group]=dict(perArmGames=2*len(seeds)*len(rivals),
            points={v:round(sum(rate[v])*2*len(rivals),2) for v in variants},contrasts=gains)
    failures=[r["id"] for r in rows if r["forfeit"]]
    mechanism={}
    for v in variants:
        rs=[r for r in rows if r["variant"]==v]
        totals=Counter()
        for r in rs:
            s=r["seats"][r["color"]]
            totals.update({k:s[k] for k in ("attempts","expired","panels","threatSwitches","mobilitySwitches","turns")})
            totals["terminalOnReply"]+=sum(d["terminalOnReply"] for d in r["decisions"])
        mechanism[v]=dict(totals)
    qualified=[]
    for v in ("combined","threat"):
        gain=lambda g:panels[g]["contrasts"][v+"-ordinary"]
        if (stage=="match" and not failures and gain("field")["delta"]>=.05 and gain("field")["paired95"][0]>0
            and panels["v7"]["points"][v]>=1.2*len(seeds) and gain("v7")["delta"]>0
            and all(gain(r)["delta"]>=0 for r in p["opponents"])
            and mechanism[v]["threatSwitches"] and (v!="combined" or
                panels["obscuro"]["contrasts"]["combined-mobility"]["delta"]>0)):
            qualified.append(v)
    return dict(games=len(rows),panels=panels,forfeits=failures,mechanism=mechanism,qualifies=qualified)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(plan["id"]), patch.object(field,"build",build), patch.object(field,"fixture",fixtures), \
             patch.object(field,"summarize",summarize), patch.object(field,"__file__",__file__):
            field.run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan,Path(sys.argv[2]))
