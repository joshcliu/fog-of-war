"""Freeze hidden-mobility v1, then play matched fresh opening blocks against four rivals."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_hidden_mobility.build import build
from benchmarks.v7_compiled_view import field as prior
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.v6_misty_transfers import isolation

jobs, bank = prior.jobs, prior.bank
read, save, sha = bank.read, bank.shared.save, bank.shared.sha
ref = bank.matches.referee
SIDES = ("white","black")

def install(p,out):
    build(ROOT/p["frozenExperiment"]/"sources",out)
    misty = ROOT/".build"/p["id"]
    bank.unpack(ROOT/p["mistyArchive"],misty,p["remoteHashes"][p["mistyArchive"]])
    adapter = misty/"benchmarks/misty_deadline_contract/adapter.py"
    # Feed the prescribed first move into the same own-action ledger Misty uses in play.
    code = bank.replace(adapter.read_text(),"        self.own=chosen",'''        opening=os.environ["MATCH_OWN_START"].split(",")
        index=getattr(self,"opening_index",0)
        if index<len(opening):
            chosen=next(m for m in legal if m.uci()==opening[index])
            row["move"]=chosen.uci()
            row["source"]="prefix"
            self.opening_index=index+1
        self.own=chosen''')
    compile(code,str(adapter),"exec")
    adapter.write_text(code)
    rules = out/"greedy.py"
    original = (ROOT/"vendor/mit-starter/baseline.py").read_text()
    code = bank.replace(original,"    current = None","    opening=__import__('os').environ['MATCH_OWN_START'].split(',')\n    current = None")
    code = bank.replace(code,"        move = max(moves, key=score)",'''        move = max(moves, key=score)
        if opening:
            forced=opening.pop(0)
            move=next(m for m in moves if m.uci()==forced)''')
    compile(code,str(rules),"exec")
    rules.write_text(code)
    return dict(brain=sha(out/"brain"),sources={x.name:sha(x) for x in (out/"sources").iterdir() if x.is_file()},
                mistyPrefixAdapter=sha(adapter),rulesPrefixAdapter=sha(rules),parent=p["release"])

def fixture(p,stage):
    lines = p["openings"] if stage=="match" else p["safetyOpenings"]
    for i,opening in enumerate(lines):
        seed=p["firstSeed" if stage=="match" else "safetySeed"]+i
        for rival in p["opponents"]:
            for arm in ("ordinary","challenger"):
                for color in SIDES:
                    yield dict(id=f"{rival}-{seed}-{arm}-{color}",stage=stage,seed=seed,opening=opening,
                               arm=arm,color=color,opponent=rival,
                               whiteSeed=seed+100000*(i%2),blackSeed=seed+100000*(1-i%2))

def command(p,s,side,out,dest):
    focal = side==s["color"]
    name = s["arm"] if focal else s["opponent"]
    seed,log = s[side+"Seed"],dest/(side+".jsonl")
    first = ",".join(s["opening"][SIDES.index(side)::2])
    if name=="greedy":
        return ["env","PYTHONPATH="+str(ROOT/"vendor/mit-starter"),"MATCH_OWN_START="+first,
                sys.executable,"-Bu",str(out/"greedy.py"),"--seed",str(seed)]
    if name=="misty":
        return ["env","MATCH_OWN_START="+first,sys.executable,"-I","-S","-B",
                str(ROOT/".build"/p["id"]/"launch.py"),"--seed",str(seed),"--metrics",str(log)]
    v6 = name=="v6"
    brain = (out/"brain" if name=="challenger" else ROOT/p["reserveBrain"] if v6 else ROOT/p["frozenExperiment"]/"brain")
    args=jobs.actor(p,log,seed,brain,tactical=not v6)
    if name=="challenger": args.insert(1,"FOGITOS_HIDDEN_MOBILITY=1")
    return args+["--laboratory"]

def play(p,dest):
    s = read(dest/"spec.json")
    out=ROOT/p["output"]
    argv=[command(p,s,side,out,dest) for side in SIDES]
    clock = p["clock"]
    save(dest/"receipt.json",dict(commands=argv,clock=clock,opening=s["opening"],affinity=sorted(os.sched_getaffinity(0))))
    class OpeningBot(ref.Bot):
        def _move(self,remaining):
            index=getattr(self,"opening_turn",0)*2+int(not self.side)
            if index<len(s["opening"]) and "--laboratory" in self.argv:
                self.send("prefix "+s["opening"][index])
            self.opening_turn=getattr(self,"opening_turn",0)+1
            return super()._move(remaining)
    events=[]
    names=[s["arm"] if side==s["color"] else s["opponent"] for side in SIDES]
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",prior.PatientStops):
        ctor=bank.shared.limited_bot(bank.shared.isolated_bot(OpeningBot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(ref,"Bot",ctor):
            game=ref.run_match(*argv,base=clock[0],increment=clock[1],match_id=s["id"],white_name=names[0],black_name=names[1])
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    assert not any(e.get("unresolvedStop") for e in events)
    frames=game["frames"]
    actual=[f["move"] for f in frames[1:1+len(s["opening"])]]
    assert actual==s["opening"][:len(actual)]
    both={}
    for seat,side in enumerate(SIDES):
        file=dest/(side+".jsonl")
        if not file.exists():
            assert names[seat]=="greedy" or game.get("failedSide")
            continue
        turns=[json.loads(line) for line in file.read_text().splitlines()]
        accepted=frames[seat+1::2]
        assert len(accepted)-1<=len(turns)<=len(accepted)+int(game.get("failedSide")==side)
        for t,f in zip(turns,accepted):
            assert t["move"]==f["move"]
            assert abs(t.get("bank",t.get("inputClockSeconds"))-frames[f["ply"]-1]["clocks"][seat])<.0001
        bank.shared.compress(file)
        body=turns[len(s["opening"])//2:len(accepted)]
        stats=dict(turns=len(body),switches=sum(t.get("mobilitySwitch",False) for t in body),
                   compared=sum(t.get("mobilityCompared",False) for t in body),endClock=frames[-1]["clocks"][seat],
                   sources=dict(Counter(t.get("decisionSource",t.get("source")) for t in body)))
        if names[seat]!="misty":
            stats.update(overflow=any(t.get("overflowUpdates",0)>0 for t in body),
                         empty=any(t.get("empty",False) for t in body),
                         fallbackTurns=sum(t["decisionSource"]!="search" for t in body),
                         beliefSeconds=sum(t.get("beliefSeconds",0) for t in body))
        if names[seat]!="challenger": assert stats["compared"]==0
        both[side]=stats
    score={"1-0":int(s["color"]=="white"),"0-1":int(s["color"]=="black"),"1/2-1/2":.5}
    save(dest/"audited.json",dict(s,points=score[game["result"]],forfeit=game.get("failedSide"),reason=game["reason"],
                                  plies=len(frames)-1,seats=both))

def summarize(p,stage,rows):
    expected={r["id"]:r for r in fixture(p,stage)}
    assert len(rows)==len(expected)==len({r["id"] for r in rows})
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    cells=defaultdict(dict)
    for r in rows: cells[r["opponent"],r["seed"],r["color"]][r["arm"]]=r
    seeds=sorted({r["seed"] for r in rows})
    panels={}
    def interval(vals):
        rng=random.Random(p["bootstrapSeed"])
        draws=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
        return [draws[249],draws[9749]]
    xs={}
    for rival in p["opponents"]:
        values=[]
        for seed in seeds:
            def delta(side):
                arms=cells[rival,seed,side]
                return arms["challenger"]["points"]-arms["ordinary"]["points"]
            values.append(mean(delta(side) for side in SIDES))
        xs[rival]=values
        panels[rival]=dict(delta=mean(values),paired95=interval(values))
        for arm in ("ordinary","challenger"):
            group=[r for r in rows if r["opponent"]==rival and r["arm"]==arm]
            panels[rival][arm]=dict(points=sum(r["points"] for r in group),games=len(group),
                byColor={s:sum(r["points"] for r in group if r["color"]==s) for s in SIDES},
                score95=interval([mean(cells[rival,i,s][arm]["points"] for s in SIDES) for i in seeds]))
    all_delta=[mean(v) for v in zip(*xs.values())]
    failures=[r["id"] for r in rows if r["forfeit"]]
    ci=interval(all_delta)
    qualifies=(stage=="match" and not failures and mean(all_delta)>=.05 and ci[0]>0 and
               panels["v7"]["challenger"]["points"]>=1.2*len(seeds) and panels["v7"]["delta"]>0 and
               all(panels[k]["delta"]>=0 for k in p["opponents"]))
    return dict(games=len(rows),panels=panels,delta=mean(all_delta),paired95=ci,forfeits=failures,qualifies=qualifies)

def run(p,path):
    assert bank.state()==1
    out=ROOT/p["output"]
    pins=p["hashes"]|p["remoteHashes"]
    for name,h in pins.items(): assert sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    receipt=install(p,out)
    save(out/"build.json",receipt)
    alloc=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=alloc["lanes"]
    save(out/"allocation.json",alloc)
    def check(i):
        d=out/"isolation"/str(i)
        d.mkdir(parents=True)
        res=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",d],d/"worker",i,timeout=120)
        return res["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool: checks=list(pool.map(check,range(len(lanes))))
    assert all(checks)
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    for side in SIDES:
        d=out/"parity"/side
        d.mkdir(parents=True)
        save(d/"result.json",jobs.probe(p,d,dict(stage="parity",white=side=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(p,path,stage,list(fixture(p,stage)),lanes)
        result=summarize(p,stage,rows)
        assert sha(out/"brain")==receipt["brain"]
        save(out/(stage+"-summary.json"),result)
        if stage=="safety" and (result["forfeits"] or not any(
            t.get("switches",0) for row in rows for t in row["seats"].values())): break
    save(out/"result.json",dict(stage=stage,summary=result))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(plan["id"]): run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(prior.isolated_bank_study,"ObservedStops",prior.PatientStops):
            prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else: play(plan,Path(sys.argv[2]))
