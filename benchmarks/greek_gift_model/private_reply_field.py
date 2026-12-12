"""Test learned expansion ordering with two paired controls across three opponents."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.private_reply_build import build
from benchmarks.greek_gift_model.private_reply_contract import check_behavior, check_scorer
from benchmarks.v7_information_cost import sighting_field as field

read, save, digest = field.read, field.save, field.digest
bank, jobs, infra = field.bank, field.jobs, field.infra


def launch(plan, spec, focal, seed, log):
    if not focal:
        return infra.launch(plan,spec,False,seed,log)
    mode=spec["arm"]
    path=plan["frozenExperiment"] if mode=="ordinary" else plan["output"]
    args=jobs.actor(plan,log,seed,ROOT/path/"brain")
    args.insert(1,"FOGITOS_REPLY_EXPANSION="+("off" if mode=="ordinary" else mode))
    return args


def play(p, dest):
    base=bank.audit_game
    def audit(plan, folder, spec, table):
        row=base(plan,folder,spec,table)
        side=spec["color"]
        with gzip.open(folder/"replay.json.gz","rt") as f:
            accepted=len(json.load(f)["frames"][int(side=="black")+1::2])
        log=folder/(side+".jsonl.gz")
        turns=(bank.traces(log) if log.exists() else [])[:accepted]
        guided=[t for t in turns if "guidedReplyDraws" in t]
        assert (not guided) or spec["arm"]!="ordinary"
        assert all(0<=t["guidedReplyExpansions"]<=min(t["guidedReplyDraws"],t["expansions"]) for t in guided)
        return dict(row,orderedTurns=sum(t["guidedReplyDraws"]>0 for t in guided),
                    orderedWalks=sum(t["guidedReplyDraws"] for t in guided),
                    orderedExpansions=sum(t["guidedReplyExpansions"] for t in guided))
    with patch.object(field,"launch",launch),patch.object(bank,"audit_game",audit):
        field.play(p,dest)


def summarize(p,rows):
    expected={s["id"]:s for s in infra.roster(p,"match")}
    assert len(rows)==len(expected)==len({r["id"] for r in rows})
    points=defaultdict(dict)
    panels={}
    failures=[]
    for r in rows:
        assert all(r[k]==v for k,v in expected[r["id"]].items())
        points[r["opponent"],r["seed"],r["color"]][r["arm"]]=r["points"]
        if r["forfeit"] or r["missingTrace"]:
            failures.append(dict(id=r["id"],forfeit=r["forfeit"],missing=r["missingTrace"]))
    for arm in p["arms"]:
        selected=[r for r in rows if r["arm"]==arm]
        panels[arm]=dict(games=len(selected),points=sum(r["points"] for r in selected),
            byOpponent={o:sum(r["points"] for r in selected if r["opponent"]==o) for o in p["opponents"]},
            byColor={c:sum(r["points"] for r in selected if r["color"]==c) for c in ("white","black")},
            counts={k:sum(r[k] for r in selected) for k in ("accepted","iterations","expansions","orderedTurns","orderedWalks","orderedExpansions")})
    def contrast(control):
        strata={}
        for o in p["opponents"]:
            by_seed=defaultdict(list)
            for (opponent,seed,_), arms in points.items():
                if opponent==o:
                    by_seed[seed].append(arms["learned"]-arms[control])
            assert all(len(v)==2 for v in by_seed.values())
            strata[o]=[mean(v) for _,v in sorted(by_seed.items())]
        rng=random.Random(p["bootstrapSeed"])
        samples=sorted(mean(mean(rng.choices(s,k=len(s))) for s in strata.values()) for _ in range(10000))
        return dict(delta=mean(mean(s) for s in strata.values()),paired95=[samples[249],samples[9749]],
                    byOpponent={o:mean(s) for o,s in strata.items()})
    against={a:contrast(a) for a in ("ordinary","capture")}
    ordinary=against["ordinary"]
    active=all(any(r["orderedExpansions"] for r in rows if r["arm"]==a and r["color"]==c and r["opponent"]==o)
               for a in ("learned","capture") for c in ("white","black") for o in p["opponents"])
    passed=bool(active and not failures and ordinary["delta"]>=.05 and min(ordinary["byOpponent"].values())>=0
                and ordinary["byOpponent"]["v7"]>0 and against["capture"]["delta"]>0)
    return dict(games=len(rows),panels=panels,learnedMinus=against,failures=failures,active=active,
                qualifiesForReplication=passed)


def run(p,path):
    out=ROOT/p["output"]
    pins=p["hashes"]|p["remoteHashes"]
    for f,h in pins.items():
        assert digest(ROOT/f)==h,f
    assert bank.state()==1 and read(ROOT/p["transfer"])["passed"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    build(p,out)
    save(out/"scorer.json",check_scorer(p,out/"reply_probe"))
    folder=ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],folder,pins[p["mistyArchive"]])
    adapter=folder/"benchmarks/misty_deadline_contract/adapter.py"
    adapter.write_text(bank.replace(adapter.read_text(),"        self.own=chosen\n",
                            '        row["decisionSource"]=row["source"]\n        self.own=chosen\n'))
    generated={str(f.relative_to(out)):digest(f) for f in [out/"brain",out/"reply_probe",*sorted((out/"sources").glob("*"))] if f.is_file()}
    save(out/"build.json",dict(files=generated,adapter=digest(adapter)))
    alloc=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=alloc["lanes"]
    save(out/"allocation.json",alloc)
    def qualify(i):
        dest=out/"qualification"/str(i)
        dest.mkdir(parents=True)
        run=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--check",str(i),dest],dest/"worker",i,timeout=360)
        assert run["returncode"]==0,(dest/"worker/stderr.txt").read_text()[-1800:]
        return read(dest/"contract.json")
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        checks=list(pool.map(qualify,range(len(lanes))))
    assert len(lanes)>=2 and len(checks)==len(lanes)
    save(out/"qualification.json",checks)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    with patch.object(jobs,"__file__",__file__):
        rows=jobs.execute(p,path,"match",infra.roster(p,"match"),lanes)
    for f,h in pins.items():
        assert digest(ROOT/f)==h,f
    assert all(digest(out/f)==h for f,h in generated.items())
    save(out/"result.json",summarize(p,rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(plan["id"]):
            run(plan,path)
    elif sys.argv[2]=="--check":
        lane=int(sys.argv[3])
        folder=Path(sys.argv[4])
        with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
            infra.isolated_bank_study.lane_contract(folder)
        record=dict(lane=lane,isolation=True)
        if lane<2:
            record["behavior"]=check_behavior(plan,("white","black")[lane],ROOT/plan["frozenExperiment"]/"brain",ROOT/plan["output"]/"brain")
        save(folder/"contract.json",record)
    else:
        play(plan,Path(sys.argv[2]))
