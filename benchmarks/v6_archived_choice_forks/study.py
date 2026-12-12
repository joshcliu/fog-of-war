"""Counterfactual terminal games from an archived ordinary decision."""
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import sys
import time
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_forced_pairs.family import play_arm
from benchmarks.v6_live_forks import family as live

def read(path):
    return json.loads(path.read_bytes())

def one(plan,index,dest):
    folder=ROOT/plan["archive"];spec=read(folder/"spec.json")
    with gzip.open(folder/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    names=("white","black")
    trace=[]
    for side in names:
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:trace.append({r["decision"]:r for r in map(json.loads,f)})
    game=live.Game()
    pending=[[],[]];seq=[0,0];actual=["-","-"];last=[None,None]
    own=0;ply=2*(plan["turn"]-1)+own
    args=[SimpleNamespace(brain=ROOT/plan["labBrain"],engine=ROOT/plan["stockfish"],role="candidate",
                          rounds=0,seed=spec[n+"Seed"],laboratory=False,metrics=None) for n in names]
    divergent=[0,0];prefix_choices=[[],[]]
    with ExitStack() as scope:
        actors=[]
        for side,a in enumerate(args):
            bots=[Worker(a,r,names[side][0]) for r in ("candidate","standby")]
            for w in bots:scope.callback(w.close)
            actors.append(bots)
        for j,frame in enumerate(frames[:ply+1]):
            who=game.seat;seq[who]+=1
            assert frame==live.referee.make_frame(game.board,frame["clocks"],frame["move"]) and game.clocks==frame["clocks"]
            for s,n in enumerate(names):pending[s].append(frame[n])
            bank=frame["clocks"][who];end=time.monotonic()+max(.01,bank-min(2.,bank*.25))
            msg=wire(seq[who],actual[who],"-",bank,end,pending[who]);pending[who]=[]
            for bot in actors[who]:bot.send(msg)
            replies=[bot.read(max(time.monotonic()+5,end+15)) for bot in actors[who]]
            assert all(r and r["seq"]==seq[who] for r in replies)
            last[who]=replies[0];move=frames[j+1]["move"];actual[who]=move
            legal={m.uci() for m in live.referee.fow_moves(game.board)}
            assert move in legal and all(r["choice"]=="-" or r["choice"] in legal for r in replies)
            divergent[who]+=replies[0]["choice"]!=move
            prefix_choices[who].append(replies[0]["choice"])
            # Next archived clock is after its two-second increment.
            game.clocks[who]=frames[j+1]["clocks"][who]-2
            if j==ply:break
            assert live.commit(game,{"move":move}) is None
        assert who==own and actual[own]==plan["moves"][0]
        assert all(last[s]["choice"]!="-" and last[s]["positions"]==trace[s][seq[s]]["positions"] for s in range(2))
        game.pending=pending
        seats=[live.Seat(live.CONTROL,a,names[s][0],actors[s],(seq[s],actual[s])) for s,a in enumerate(args)]
        # Raw worker lifetimes are already owned by scope. Controllers close idempotently.
        for seat in seats:scope.callback(seat.close)
        seed=plan["futureSeeds"][index];order=list(range(2));random.Random(seed).shuffle(order)
        shared.save(dest/"endpoint.json",dict(clocks=game.clocks,positions=[r["positions"] for r in last],
                    natural=[r["choice"] for r in last],original=actual,divergent=divergent,choices=prefix_choices,
                    order=order,seed=seed))
        branches={}
        for i in order:
            action=plan["moves"][i]
            branches[action]=play_arm(seats,game,{"move":actual[own]},own,action,seed,dest,action,False)
        a,b=(branches[m] for m in plan["moves"])
        assert a["probes"]==b["probes"] and a["startClocks"]==b["startClocks"]
        for x,y in zip(a["snapshot"],b["snapshot"],strict=True):
            assert x["seq"]==y["seq"] and x["workers"]==y["workers"]
        shared.save(dest/"pair.json",branches)

def run(plan,path):
    assert state()==1
    for k,h in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/k)!=h:raise ValueError(k)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    count=len(plan["futureSeeds"]);assert len(set(plan["futureSeeds"]))==count
    allocation=shared.hardware(plan["resources"],count)
    shared.save(out/"allocation.json",allocation);lanes=shared.bounded.LANES=allocation["lanes"]
    def worker(i,lane):
        dest=out/str(i);dest.mkdir()
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,i],dest/"worker",lane,timeout=2400)
        if rec["returncode"]:return dict(ok=False,index=i,error=(dest/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True,index=i,arms=read(dest/"pair.json"))
    def closed(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
    results=shared.schedule(list(range(count)),lanes,worker,closed)
    scores={}
    for m in plan["moves"]:
        rows=[r["arms"][m] for r in results if r["ok"]]
        scores[m]=dict(points=sum({"1-0":1.,"1/2-1/2":.5,"0-1":0.}[r["outcome"]["result"]] for r in rows),
                       games=len(rows),forfeits=sum(bool(r["outcome"]["failedSide"]) for r in rows))
    shared.save(out/"summary.json",dict(completed=sum(r["ok"] for r in results),failures=[r for r in results if not r["ok"]],scores=scores))
    if not all(r["ok"] for r in results):raise RuntimeError("Incomplete fork campaign")

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();p=read(path)
    if len(sys.argv)==2:
        with compute_slot(p["id"]):run(p,path)
    else:
        i=int(sys.argv[2]);one(p,i,ROOT/p["output"]/str(i))
