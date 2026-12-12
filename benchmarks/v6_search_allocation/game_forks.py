"""Carry mid-solve branches forward in referee games with both private seats and clocks."""
import copy
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_forced_pairs import family as moves
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import copy_worker,make_controller,replace
from benchmarks.v6_search_allocation import build_midturn as mid
from benchmarks.v6_search_allocation.midturn_contract import branch,recv
from benchmarks.obscuro_transfer.study import audit_frames

# A deadline fallback has one outstanding packet. Resume the submitted controller
# with that original busy sequence so it discards exactly that stale reply.
_after_timeout=replace(Path(player.__file__).read_text(),"queued=deque();busy=None;seq=0;","queued=deque();busy=context[0];seq=0;")
POST_TIMEOUT=make_controller(_after_timeout)


def build(base,out):
    mid.build(base,out)
    src=out/"sources"
    snap=(ROOT/"benchmarks/v6_live_forks/snapshot.hpp").read_text()
    first=snap.index('    DIR* dir=');last=snap.index('    if(agent)for',first)
    snap=snap[:first]+'    if(!allocation_lab::single_thread())throw std::runtime_error("turn snapshot not quiescent");\n'+snap[last:]
    (src/"snapshot.hpp").write_text(snap)
    (src/"pair.hpp").write_bytes((ROOT/"benchmarks/v6_forced_pairs/pair.hpp").read_bytes())
    main=src/"brain.cpp"
    s=replace(main.read_text(),"int main(",'#include "snapshot.hpp"\n#include "pair.hpp"\nint main(')
    s=replace(s,"            size_t seq,count;",'''            if(line.rfind("LABSNAP ",0)==0){lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;}
            if(line.rfind("LABSTREAM ",0)==0){lab::future_stream(bot.get(),fallback,std::stoull(line.substr(10)));continue;}
            size_t seq,count;''')
    main.write_text(s)
    header=src/"midturn.hpp"
    s=replace(header.read_text(),"parked(const std::string& state)", "parked(const std::string& state,const std::string& manifest)")
    s=replace(s,'<<"{\\"parked\\":true,\\"state\\":\\""','<<"{\\"parked\\":true,\\"boundary\\":"<<manifest<<",\\"state\\":\\""')
    header.write_text(s)
    header=src/"search.hpp";s=header.read_text()
    s=replace(s,"allocation_mode=allocation_lab::parked(stamp.str());",'''Metrics manifest,actions;
            manifest.set("hardRemaining",deadline-parked_at);manifest.set("loopRemaining",resume_left);
            for(size_t i=0;i<actual->actions.size();++i)
                actions.fields[uci(actual->actions[i])]=array_json({actual->rm.strategy[i],actual->utilities[i],
                    actual->selected[i],actual->m2[i]/actual->count[i]});
            manifest.fields["actions"]=actions.json();
            allocation_mode=allocation_lab::parked(stamp.str(),manifest.json());''')
    s=replace(s,"double resumed=now(),paused=resumed-parked_at;",'''std::cout<<"{\\"resumed\\":true}"<<std::endl;
            double resumed=now(),paused=resumed-parked_at;''')
    # Full-tree fingerprinting is useful for the A/A contract but would charge
    # a laboratory measurement to the focal bot after its move is selected.
    s=replace(s,'m.text("allocationDigest",lab_tree_digest());',"")
    header.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",main,"-o",out/"brain"],check=True)


def stage_turn(g,seats):
    i=g.seat;seat=seats[i]
    seq,actual=seat.context;seq+=1
    for j in (0,1):g.pending[j].append(live.referee.observation(g.board,j==0))
    views=g.pending[i];bank=g.clocks[i]
    g.wire_input[i].extend([*views,str(bank)]);g.pending[i]=[]
    worker,standby=seat.workers
    worker.send(b"LABMID\n");assert recv(worker)=={"armed":True}
    start=time.monotonic()
    allowance=bank-min(2.,bank*.25);hard=start+allowance
    packet=player.wire(seq,actual,"-",bank,hard,views)
    standby.send(packet);fallback=standby.read(start+bank)
    if not fallback:raise RuntimeError("standby unavailable at focal turn")
    worker.resume();worker.send(packet)
    park=worker.read(hard)
    if not park or not park.get("parked"):
        # No fork is available. Preserve this assigned case, including the event.
        return None,dict(status="unenrolled",reason="deadline or no search",reply=park,seq=seq)
    remaining=park["boundary"]["hardRemaining"]
    elapsed=allowance-remaining
    assert 0<=elapsed<bank and len(park["boundary"]["actions"])>=2
    return (park,seq,elapsed,fallback["choice"]),None


class Borrowed:
    def __init__(self,worker):self.worker=worker
    def __getattr__(self,k):return getattr(self.worker,k)
    def close(self):pass


def one_branch(origin,seats,staged,mode,tag,dest,limit,continuation_seed):
    park,seq,elapsed,standby_choice=staged
    game=copy.deepcopy(origin);side=game.seat;seat=seats[side];bank=game.clocks[side]
    with branch(seat.workers[0],park["state"]) as child, ExitStack() as scope:
        opponent,_=seats[1-side].snapshot();scope.callback(opponent.close)
        backup,_=copy_worker(seat.workers[1]);scope.callback(backup.close)
        child.send(("RUN "+mode+"\n").encode());assert recv(child)=={"resumed":True}
        start=time.monotonic();answer=child.read(start+park["boundary"]["hardRemaining"])
        busy=answer is None
        if busy:child.pause()
        else:assert answer["seq"]==seq
        cost=elapsed+time.monotonic()-start;game.clocks[side]=max(0.,bank-cost)
        if cost>bank:
            outcome=game.forfeit("Time forfeit")
            if busy:child.resume()
            live.log_game(dest,tag,game,outcome)
            return dict(tag=tag,outcome=outcome,clockCost=cost,choice=None,activated=0)
        chosen=standby_choice;source="deadline"
        if answer:
            if answer["choice"]!="-":chosen=answer["choice"];source="search"
            else:source="empty" if answer.get("empty") else "searchDeadline"
        row=dict(**(answer or {}),move=chosen,decisionSource=source,decision=seq,bank=bank,replySeconds=cost,
                 discardedStale=0,backlog=int(busy))
        focal=live.Seat(POST_TIMEOUT if busy else live.CONTROL,seat.args,seat.side,
                        workers=[Borrowed(child),Borrowed(backup)],context=(seq,chosen))
        scope.callback(focal.close)
        # Reseed subsequent decisions only, after the current search and before
        # any seat advances. A still-busy worker must consume its packet first.
        if continuation_seed is not None:
            
            for j,actor in enumerate([focal,opponent] if side==0 else [opponent,focal]):
                for k,worker in enumerate(actor.workers):
                    if busy and actor is focal and k==0:continue
                    seed=continuation_seed+2*j+k
                    assert moves.lab(worker,f"LABSTREAM {seed}")["seed"]==seed
        actors=[focal,opponent] if side==0 else [opponent,focal]
        failure=live.commit(game,row)
        result=failure or live.play(game,actors,limit=limit)
        
        if result is None:
            if limit==800:raise RuntimeError("continuation ended without a result")
            result=dict(result="*",failedSide=None,reason="fixed-work qualification horizon")
        if child.stopped:
            child.resume()
            recv(child)  # Drain the outstanding stale reply after play has ended.
        live.log_game(dest,tag,game,result)
        if result["result"]!="*":audit_frames(dict(frames=game.frames,**result),800)
        return dict(tag=tag,outcome=result,clockCost=cost,choice=chosen,source=source,
                    futureStreamsSynchronized=not busy,activated=row.get("targetCompleted",0),prefixIterations=row.get("prefixIterations"),
                    tailMoves=[r["move"] for r in game.trace[len(origin.trace):]])


def family(p,spec,dest):
    side=spec["side"];fixed=spec["stage"]=="contract"
    with ExitStack() as scope:
        seats=[]
        for i in (0,1):
            args=SimpleNamespace(brain=str(ROOT/p["output"]/"brain"),role="candidate" if i==side else spec["opponent"],
                                 engine=str(ROOT/p["stockfish"]),laboratory=False,metrics=None,seed=spec["seed"]+1000000*i,rounds=12 if fixed else 0)
            seat=live.Seat(live.CONTROL,args,("w","b")[i]);scope.callback(seat.close);seats.append(seat)
        g=live.Game();end=live.play(g,seats,spec["ply"])
        if end:return dict(id=spec["id"],ok=True,status="unenrolled",reason="prefix ended",outcome=end)
        if any(s.context is None for s in seats):return dict(id=spec["id"],ok=True,status="unenrolled",reason="busy prefix")
        assert g.seat==side
        staged,missing=stage_turn(g,seats)
        if missing:return dict(id=spec["id"],ok=True,**missing)
        park=staged[0]
        (dest/"boundary.json").write_text(json.dumps(dict(privateWire=g.wire_input[side],bank=g.clocks[side],
            privateOwnMoves=[r["move"] for r in g.trace[side::2]],state=park["state"],features=park["boundary"]),indent=2)+"\n")
        live.log_game(dest,"origin",g,dict(result="*",reason="fork origin"))
        arms=[]
        for mode,tag,seed in spec["arms"]:
            r=one_branch(g,seats,staged,mode,tag,dest,len(g.trace)+5 if fixed else 800,seed)
            arms.append(r);(dest/(tag+".json")).write_text(json.dumps(r)+"\n")
        seats[side].workers[0].send(b"RUN native\n")
        assert recv(seats[side].workers[0])=={"resumed":True}
        assert recv(seats[side].workers[0])["seq"]==staged[1]
        if fixed:
            a,b=arms[:2]
            assert a["source"]==b["source"]=="search" and a["choice"]==b["choice"] and a["tailMoves"]==b["tailMoves"]
        return dict(id=spec["id"],ok=True,status="complete",side=side,arms=arms)
