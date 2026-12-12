"""Paired ordinary continuations from close, retrospectively selected v6 losses."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve.player import Worker,wire
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_forced_pairs.family import play_arm


def read(path):
    return json.loads(path.read_bytes())


def one(plan,job,dest):
    case=plan["cases"][job["case"]]
    folder=ROOT/case["archive"]
    spec=read(folder/"spec.json")
    with gzip.open(folder/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    sides=("white","black")
    own=sides.index(case["seat"])
    game=live.Game()
    seq=[0,0];actual=["-","-"];pending=[[],[]]
    natural=[None,None];diverged=[0,0]
    ply=case["ply"]
    assert frames[ply+1]["move"]==case["original"] and own==ply%2
    assert len(frames)==ply+2
    with ExitStack() as scope:
        parameters=[]
        bots=[]
        for i,side in enumerate(sides):
            args=SimpleNamespace(brain=ROOT/plan["labBrain"],engine=ROOT/plan["stockfish"],
                role="candidate",seed=spec[side+"Seed"],rounds=0,laboratory=False,metrics=None)
            parameters.append(args)
            pair=[]
            for role in ("candidate","standby"):
                w=Worker(args,role,side[0]);scope.callback(w.close);pair.append(w)
            bots.append(pair)
        for i in range(ply+1):
            frame=frames[i];who=i%2
            assert live.end(game) is None and game.seat==who
            assert game.clocks==frame["clocks"] and live.referee.make_frame(game.board,game.clocks,frame["move"])==frame
            for j,side in enumerate(sides):pending[j].append(frame[side])
            seq[who]+=1;bank=game.clocks[who]
            deadline=time.monotonic()+max(.01,bank-min(2.,bank*.25))
            packet=wire(seq[who],actual[who],"-",bank,deadline,pending[who]);pending[who]=[]
            for bot in bots[who]:bot.send(packet)
            answers=[bot.read(deadline+15) for bot in bots[who]]
            assert all(ans and ans["seq"]==seq[who] for ans in answers)
            natural[who]=answers[0]
            move=frames[i+1]["move"]
            legal={m.uci() for m in live.referee.fow_moves(game.board)}
            assert move in legal and all(ans["choice"]=="-" or ans["choice"] in legal for ans in answers)
            actual[who]=move
            diverged[who]+=natural[who]["choice"]!=move
            game.clocks[who]=frames[i+1]["clocks"][who]-2
            if i<ply:assert live.commit(game,{"move":move}) is None
        sizes=[]
        for i,side in enumerate(sides):
            with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
                reference=next(row for row in map(json.loads,f) if row["decision"]==seq[i])
            assert natural[i]["choice"]!="-" and natural[i]["positions"]==reference["positions"]
            sizes.append(reference["positions"])
        game.pending=pending
        seats=[live.Seat(live.CONTROL,args,sides[i][0],bots[i],(seq[i],actual[i])) for i,args in enumerate(parameters)]
        for seat in seats:scope.callback(seat.close)
        shared.save(dest/"endpoint.json",dict(beliefs=sizes,clocks=game.clocks,diverged=diverged,
            natural=[r["choice"] for r in natural],case=case,job=job))
        placements=[("original",case["original"]),("alternative",case["alternative"])]
        random.Random(job["seed"]).shuffle(placements);branches={}
        for label,action in placements:
            branches[label]=play_arm(seats,game,{"move":actual[own]},own,action,job["seed"],dest,label,False)
        a,b=branches["original"],branches["alternative"]
        assert a["startClocks"]==b["startClocks"] and a["probes"]==b["probes"]
        for x,y in zip(a["snapshot"],b["snapshot"],strict=True):
            assert x["seq"]==y["seq"] and x["workers"]==y["workers"]
        assert a["plies"]==0 and a["outcome"]["reason"]=="King capturable" and a["outcome"]["result"]==("0-1" if own==0 else "1-0")
        shared.save(dest/"pair.json",branches)
        return {k:v["outcome"] for k,v in branches.items()}


def run(p,path):
    assert state()==1
    for k,h in (p["hashes"]|p["remoteHashes"]).items():
        if shared.sha(ROOT/k)!=h:raise ValueError(k)
    out=ROOT/p["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    jobs=p["jobs"];assert len(jobs)==len(set(j["seed"] for j in jobs))==32
    alloc=shared.hardware(p["resources"],32);lanes=shared.bounded.LANES=alloc["lanes"]
    shared.save(out/"allocation.json",alloc)
    def worker(job,lane):
        dest=out/str(job["seed"]);dest.mkdir()
        run=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,job["case"],job["seed"]],
                                      dest/"worker",lane,timeout=2700)
        if run["returncode"]:return dict(ok=False,job=job,error=(dest/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,job=job,outcomes={k:v["outcome"] for k,v in read(dest/"pair.json").items()})
    def publish(r):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(r),file=f)
    closed=shared.schedule(jobs,lanes,worker,publish)
    scores={}
    for i,case in enumerate(p["cases"]):
        rr=[r for r in closed if r["ok"] and r["job"]["case"]==i]
        own=case["seat"];win="1-0" if own=="white" else "0-1"
        moves={}
        for arm in ("original","alternative"):
            results=[r["outcomes"][arm] for r in rr]
            moves[arm]=dict(points=sum(1 if r["result"]==win else .5 if r["result"]=="1/2-1/2" else 0 for r in results),
                results=dict(Counter(r["result"] for r in results)),forfeits=sum(bool(r.get("failedSide")) for r in results))
        scores[case["id"]]=moves
    failures=[r for r in closed if not r["ok"]]
    shared.save(out/"result.json",dict(scores=scores,completed=len(closed)-len(failures),failures=failures))
    print(json.dumps(scores),flush=True)
    if failures:raise RuntimeError("Some endpoints failed; see individual receipts")


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=read(path)
    if len(sys.argv)>2:
        job=dict(case=int(sys.argv[2]),seed=int(sys.argv[3]))
        assert job in p["jobs"]
        one(p,job,ROOT/p["output"]/str(job["seed"]))
    else:
        with compute_slot(p["id"]):run(p,path)
