"""Prepare all-action values at recurring private openings and test a live root warm start."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import gzip
import json
import math
import os
from pathlib import Path
import random
from statistics import mean
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import connected_book_match as original
from benchmarks.greek_gift_model.prepared_position_build import build
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.public_policy.private_stream import Stream
from benchmarks.v5_deadline_reserve.player import Worker, wire

bank, jobs, infra = original.bank, original.jobs, original.infra
read, save, digest = original.read, original.save, original.baseline.digest


def raw_key(case):
    events = [case["side"][0]]
    for step in case["steps"]:
        events.extend("v"+v for v in step["views"])
        if "own" in step:
            events.append("m"+step["own"])
    return "|".join(events)


def inspect(plan, case, brain, seed, rounds, extra):
    side = case["side"]
    prefix = OpeningBook({}, side, 0)
    stream = Stream(side)
    options = SimpleNamespace(brain=str(brain), role="candidate", seed=seed,
                              engine=str(ROOT/plan["stockfish"]),rounds=rounds)
    frozen = ROOT/plan["frozenExperiment"]
    env = dict(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", FOW_PRIOR_MODEL=str(frozen/"model"),
               FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
               FOW_PRIOR_PYTHON=str(ROOT/plan["modelPython"]))
    results = []
    previous = "-"
    with patch.dict(os.environ,env | extra), closing(Worker(options,"candidate",side[0])) as worker:
        for turn, step in enumerate(case["steps"],1):
            views=step["views"]
            key=prefix.observe(views)
            for v in views:
                features=stream.observe(v,180.)
            end=time.monotonic()+120.
            worker.send(wire(turn,previous,"-",180.,end,views))
            r=worker.read(end+2)
            assert r and r["seq"]==turn and r["choice"] in features["legal"]
            assert r["iterations"]>=rounds and r["rootWorlds"]>0
            if "openingActionValues" in r:
                values=r["openingActionValues"]
                assert set(values)==set(features["legal"]) and all(math.isfinite(v) for v in values.values())
            if "own" in step:
                previous=step["own"]
                assert previous in features["legal"]
                stream.record(previous)
                prefix.commit(previous)
            results.append(r)
    assert key==case["key"] and len(results)==case["turn"]
    return results


def train(plan, index, folder):
    case=read(ROOT/plan["inputs"])[index]
    out=ROOT/plan["output"]
    values=[]
    receipts=[]
    for i in range(plan["teacherSeedsPerPosition"]):
        seed=plan["teacherSeed"]+100*index+i
        end=inspect(plan,case,out/"brain",seed,plan["teacherRounds"],{"FOGITOS_EXPORT_OPENING":"1"})[-1]
        values.append(end["openingActionValues"])
        receipts.append(dict(seed=seed, **{k:end[k] for k in
                  ("choice","strategy","iterations","expansions","positions","rootWorlds","openingActionValues")}))
    combined={k:mean(v[k] for v in values) for k in values[0]}
    save(folder/"teacher.json",dict(key=case["key"],values=combined,runs=receipts))


def launch(plan, spec, focal, seed, log):
    if not focal:
        return infra.launch(plan,spec,False,seed,log)
    out=ROOT/plan["output"]
    native=ROOT/plan["frozenExperiment"]/"brain"
    arm=spec["arm"]
    argv=jobs.actor(plan,log,seed,out/"brain" if arm=="prepared" else native)
    if arm!="ordinary":
        argv[argv.index(str(Path(jobs.player.__file__)))]=str(out/"trunk-player.py")
        argv[1:1]=["PYTHONPATH="+str(ROOT),"FOGITOS_GREEK_CONNECTED_BOOK=on"]
    if arm=="prepared":
        argv.insert(1,"FOGITOS_PREPARED_POSITIONS="+str(out/"values.tsv"))
    return argv


def play(plan, folder):
    audit_base=bank.audit_game
    targets={x["key"] for x in read(ROOT/plan["inputs"])}
    def audit(p,dest,s,table):
        row=audit_base(p,dest,s,table)
        with gzip.open(dest/"replay.json.gz","rt") as f:
            frames=json.load(f)["frames"]
        with gzip.open(dest/"isolation.json.gz","rt") as f:
            assert not any(e.get("unresolvedStop") for e in json.load(f))
        color=s["color"]
        log=dest/(color+".jsonl.gz")
        turns=bank.traces(log) if log.exists() else []
        prefix=OpeningBook({},color,0)
        book=original.ConnectedBook(read(ROOT/p["table"]),color,s[color+"Seed"]+511)
        opening=[]
        for i,r in enumerate(turns[:5]):
            ply=int(color=="black")+2*i
            if ply+1>=len(frames):
                break
            views=[f[color] for f in frames[max(0,ply-1):ply+1]]
            key=prefix.observe(views)
            actual=frames[ply+1]["move"]
            assert actual==r["move"]
            if i<2 and s["arm"]!="ordinary":
                chosen,receipt=book.propose(views,r["bookNative"],r["decisionSource"])
                assert actual==chosen and all(r[k]==v for k,v in receipt.items())
            applied=s["arm"]=="prepared" and key in targets and r["decisionSource"]=="search"
            assert ("openingReach" in r)==applied
            opening.append(dict(turn=i+1,key=key,move=actual,supported=key in targets,
                used=r.get("openingReach",0)>0,iterations=r.get("iterations"),bank=r["bank"]))
            prefix.commit(actual)
        return dict(row,opening=opening)
    with patch.object(infra.isolation,"PreserveStops",infra.PatientStops), patch.object(bank,"launch_argv",launch), patch.object(bank,"audit_game",audit):
        bank.play(plan,folder,{})


def summarize(plan, rows):
    specs=infra.roster(plan,"match")
    assert len(rows)==len(specs)==len({r["id"] for r in rows})
    by_id={r["id"]:r for r in rows}
    assert all(all(by_id[s["id"]][k]==v for k,v in s.items()) for s in specs)
    panels={}
    for arm in plan["arms"]:
        group=[r for r in rows if r["arm"]==arm]
        panels[arm]=dict(points=sum(x["points"] for x in group),games=len(group),
            opponents={o:sum(x["points"] for x in group if x["opponent"]==o) for o in plan["opponents"]},
            byColor={c:sum(x["points"] for x in group if x["color"]==c) for c in ("white","black")},
            preparedDecisions=sum(s["used"] for x in group for s in x["opening"]),
            eligibleDecisions=sum(s["supported"] for x in group for s in x["opening"]),
            gamesUsingPreparation=sum(any(s["used"] for s in x["opening"]) for x in group),
            forfeits=[x["id"] for x in group if x["forfeit"]])
    pairs=defaultdict(dict)
    for r in rows:
        pairs[r["opponent"],r["seed"],r["color"]][r["arm"]]=r["points"]
    def compare(arm):
        rng=random.Random(plan["bootstrapSeed"])
        grouped={}
        for o in plan["opponents"]:
            by_seed=defaultdict(list)
            for (opp,seed,_),v in pairs.items():
                if o==opp:by_seed[seed].append(v["prepared"]-v[arm])
            assert all(len(s)==2 for s in by_seed.values())
            grouped[o]=[mean(s) for s in by_seed.values()]
        boots=sorted(mean(mean(rng.choices(v,k=len(v))) for v in grouped.values()) for _ in range(10000))
        return dict(delta=mean(mean(v) for v in grouped.values()),paired95=[boots[249],boots[9749]],
                    byOpponent={o:mean(v) for o,v in grouped.items()})
    contrasts={a:compare(a) for a in ("moves","ordinary")}
    qualified=all(c["delta"]>=.05 and min(c["byOpponent"].values())>=0 for c in contrasts.values()) and not any(p["forfeits"] for p in panels.values()) and all(any(s["used"] for r in rows if r["arm"]=="prepared" and r["color"]==color for s in r["opening"]) for color in ("white","black"))
    return dict(games=len(rows),panels=panels,preparedMinus=contrasts,qualifiesForReplication=qualified)


def run(plan,path):
    out=ROOT/plan["output"]
    frozen=ROOT/plan["frozenExperiment"]
    cases=read(ROOT/plan["inputs"])
    pins=plan["hashes"]|plan["remoteHashes"]
    for f,h in pins.items(): assert digest(ROOT/f)==h,f
    assert bank.state()==1
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    build(frozen/"sources",out)
    wrapper=bank.replace((ROOT/plan["bookSupervisor"]).read_text(),"seq<=8","seq<=2")
    (out/"trunk-player.py").write_text(wrapper)
    (out/"book.json").write_bytes((ROOT/plan["table"]).read_bytes())
    archived=ROOT/".build"/plan["id"]
    bank.unpack(ROOT/plan["mistyArchive"],archived,plan["remoteHashes"][plan["mistyArchive"]])
    adapter=archived/"benchmarks/misty_deadline_contract/adapter.py"
    adapter.write_text(bank.replace(adapter.read_text(),"        self.own=chosen\n",
        '        row["decisionSource"]=row["source"]\n        self.own=chosen\n'))
    save(out/"build.json",dict(brain=digest(out/"brain"),trunk=digest(out/"trunk-player.py"),v4Shim=digest(adapter)))
    allocation=bank.shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=allocation["lanes"]
    save(out/"allocation.json",allocation)
    def child(mode,index,dest,lane):
        info=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,mode,index,dest],dest/"worker",lane,timeout=600)
        if info["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
        return dict(ok=True,index=index)
    def qualification(spec,lane):
        return child("--teach",spec["index"],out/"teachers"/str(spec["index"]),lane)
    def ledger(item):
        with (out/"teachers.jsonl").open("a") as f: print(json.dumps(item),file=f)
    closed=bank.shared.schedule([dict(index=i) for i in range(len(cases))],lanes,qualification,ledger)
    if len(closed)!=len(cases) or not all(x["ok"] for x in closed):
        raise RuntimeError("Incomplete teachers; see teachers.jsonl")
    with (out/"values.tsv").open("x") as f:
        for i,c in enumerate(cases):
            teacher=read(out/"teachers"/str(i)/"teacher.json")
            assert c["key"]==teacher["key"]
            for action,value in sorted(teacher["values"].items()):
                print(raw_key(c),action,value,file=f)
    def qualify(i):
        dest=out/"qualification"/str(i)
        return child("--check",i,dest,i)
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        checks=list(pool.map(qualify,range(len(lanes))))
    save(out/"qualification.json",dict(checks=checks,valuesHash=digest(out/"values.tsv")))
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    roster=infra.roster(plan,"match")
    random.Random(plan["firstSeed"]).shuffle(roster)
    with patch.object(jobs,"__file__",__file__):
        rows=jobs.execute(plan,path,"match",roster,lanes)
    result=summarize(plan,rows)
    for f,h in pins.items(): assert digest(ROOT/f)==h,f
    save(out/"result.json",result)


def check(plan,index,folder):
    # Requalify process-group suspension on every allocated CPU lane.
    with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
        infra.isolated_bank_study.lane_contract(folder)
    if index>=2:return
    cases=read(ROOT/plan["inputs"])
    side=("white","black")[index]
    c=next(c for c in cases if c["side"]==side and c["turn"]==3)
    out=ROOT/plan["output"]
    frozen=ROOT/plan["frozenExperiment"]/"brain"
    def probe(binary,extra):
        return inspect(plan,c,binary,plan["probeSeed"]+index,12,extra)
    baseline=probe(frozen,{})
    off=probe(out/"brain",{})
    active=probe(out/"brain",{"FOGITOS_PREPARED_POSITIONS":str(out/"values.tsv")})
    for original_turn,dormant in zip(baseline,off,strict=True):
        assert all(original_turn[k]==dormant[k] for k in ("choice","iterations","rootWorlds","expansions","strategy"))
    assert all("openingReach" not in r for r in active[:-1]+off)
    assert active[-1]["openingReach"]>0
    save(folder/"parity.json",dict(side=side,key=c["key"],frozen=baseline[-1]["choice"],warm=active[-1]["choice"],mass=active[-1]["openingReach"]))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(plan["id"]):run(plan,path)
    elif sys.argv[2]=="--teach":
        train(plan,int(sys.argv[3]),Path(sys.argv[4]))
    elif sys.argv[2]=="--check":
        check(plan,int(sys.argv[3]),Path(sys.argv[4]))
    else:
        play(plan,Path(sys.argv[2]))
