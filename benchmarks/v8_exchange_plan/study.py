"""Three-way exchange forks with a shared actual White response in the two paid paths."""
from collections import Counter
from contextlib import ExitStack
import copy
import json
from pathlib import Path
import random
import shutil
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_exchange_plan import method
from benchmarks.v8_black_defense import study as parent

live, forks, shared = parent.live, parent.forks, parent.shared
chess = live.referee.chess
POINTS = {"1-0":0., "0-1":1., "1/2-1/2":.5}


def terminal(dest, name, game, outcome):
    assert outcome
    live.log_game(dest, name, game, outcome)
    forks.audit_frames(dict(frames=game.frames, **outcome), 800)
    return outcome


def streams(seats, seed):
    result=[]
    for side, seat in enumerate(seats):
        for i, worker in enumerate(seat.workers):
            stream=seed+2*side+i
            r=forks.lab(worker, "LABSTREAM "+str(stream))
            assert r["seed"]==stream
            result.append(r["next"])
    return result


def white_evidence(game, capture, row, table):
    board=game.board
    m=chess.Move.from_uci(row["move"])
    square=chess.Move.from_uci(capture).to_square
    before=game.frames[-1]
    legal=live.referee.fow_moves(board)
    alternatives=[x.uci() for x in legal if x.to_square==square]
    prior_attack=board.is_attacked_by(chess.WHITE,board.king(chess.BLACK))
    taken=board.piece_at(m.to_square)
    after=board.copy()
    after.push(m)
    forecast=table.get("whiteMoves",{})
    return dict(move=m.uci(), recaptured=m.to_square==square,
                visibleToWhite=before["white"][square]!="?", availableRecaptures=alternatives,
                otherCapture=m.to_square!=square and board.is_capture(m),
                captured=taken.symbol() if taken else None,
                newAttackOnBlackKing=not prior_attack and after.is_attacked_by(chess.WHITE,after.king(chess.BLACK)),
                blackSawWhiteOriginBefore=before["black"][m.from_square]!="?",
                blackSawWhiteDestinationAfter=live.referee.observation(after,False)[m.to_square]!="?",
                whiteDecisionSource=row.get("decisionSource"), whiteStrategy=row.get("strategy",{}),
                whiteBeliefBoards=row.get("positions"), whiteSearchSeconds=row.get("searchSeconds"),
                forecastForPlayedMove=forecast.get(m.uci(),0.) if forecast else None)


def play_arm(game, seats, first, table, charge, seed, dest, paid):
    path=copy.deepcopy(game)
    tag="paid" if paid else "ordinary"
    side=path.seat
    with ExitStack() as scope:
        actors, signatures=live.clone(seats, scope, side, first["move"])
        draws=streams(actors,seed)
        if paid:
            path.clocks[side]-=charge
        record=dict(snapshot=signatures, draws=draws, white=None, second=None, changed=False)
        if path.clocks[side]<=0:
            path.clocks[side]=0.
            outcome=path.forfeit("Time forfeit")
        else:
            outcome=live.commit(path,first) or live.end(path)
        record["afterCaptureClocks"]=path.clocks.copy()
        if not outcome:
            white,outcome=live.decide(path,actors)
            if not outcome:
                record["white"]=white_evidence(path, first["move"],white,table)
                outcome=live.commit(path,white) or live.end(path)
        if not outcome:
            next_views=[f["black"] for f in path.frames[-2:]]
            row,outcome=live.decide(path,actors)
            if not outcome:
                native=row["move"]
                entry=table["entries"].get("".join(next_views))
                selected,why=native,"ordinary"
                lookup_seconds=0.
                if paid:
                    lookup_start=time.monotonic()
                    if row.get("decisionSource")=="search" and all(s.context is not None for s in actors):
                        menu=(forks.lab(actors[1].workers[0],"LABEXCHANGEMENU") if entry else {})
                        selected,why=method.lookup(table,next_views,native,menu)
                    else:
                        why="ordinary search or fork unavailable"
                    lookup_seconds=time.monotonic()-lookup_start
                    path.clocks[1]-=lookup_seconds
                    if path.clocks[1]<=0:
                        path.clocks[1]=0.
                        outcome=path.forfeit("Time forfeit")
                        terminal(dest,tag,path,outcome)
                        return {"paid":outcome,"planned":outcome},record
                record["second"]=dict(native=native,selected=selected,reason=why,matched=entry is not None,
                                      views=next_views,lookupSeconds=lookup_seconds,clocksAfterSearch=path.clocks.copy(),
                                      strategy=row.get("strategy",{}))
                if selected!=native:
                    assert paid and selected in {m.uci() for m in live.referee.fow_moves(path.board)}
                    record["changed"]=True
                    live.log_game(dest,"common-second",path,dict(result="*",reason="shared second decision"))
                    case=dict(postDecisionClocks=path.clocks.copy())
                    case["postDecisionClocks"][1]+=2.
                    order=["paid","planned"]
                    random.Random(seed+1100).shuffle(order)
                    branches={}
                    for name in order:
                        move=selected if name=="planned" else native
                        branches[name]=forks.continuation(path,actors,case,move,seed+2000,dest,name,False)
                    a,b=branches["paid"],branches["planned"]
                    assert a["postDecisionClocks"]==b["postDecisionClocks"] and a["probes"]==b["probes"]
                    assert [(s["seq"],s["workers"]) for s in a["snapshot"]]==[(s["seq"],s["workers"]) for s in b["snapshot"]]
                    record["pair"]=branches
                    return {name:b["outcome"] for name,b in branches.items()},record
                outcome=live.commit(path,row)
        outcome=outcome or live.play(path,actors,800)
        terminal(dest,tag,path,outcome)
        outcomes={tag:outcome}
        if paid: outcomes["planned"]=outcome
        return outcomes,record


def check_table(t):
    if "whiteMoves" not in t:
        assert not t["entries"]
        return
    forecast=t["whiteMoves"]
    assert abs(sum(forecast.values())+t["noWhiteReplyMass"]-1)<1e-7
    assert 0<=t["recaptureMass"]<=1+1e-8 and t["modeledWhiteMass"]<=1+1e-8
    assert abs(sum(x["mass"] for x in t["entries"].values())-t["completedMass"])<1e-7
    for k,r in t["entries"].items():
        assert len(k)==128 and r["mass"]>0 and r["scores"]
        assert r["scores"][r["move"]]==max(r["scores"].values())
        assert all(-1.000001<=v<=1.000001 for v in r["scores"].values())


def qualify(p,dest):
    parity=parent.qualify(p,dest)
    case=parent.example(p)
    with ExitStack() as scope:
        _,seats,_=forks.replay_private_prefix(p,case,ROOT/p["output"]/"brain",4,scope)
        worker=seats[1].workers[0]
        table=forks.lab(worker,"LABEXCHANGE f6e5 1031 1")
        check_table(table)
        assert table["entries"] and table["stockfishCalls"]>0
        assert forks.lab(worker,"LABEXCHANGEMENU").get("f6e5")
    # Every letter of both successive private views, the menu and the margin matter.
    key="?"*128
    test={"entries":{key:dict(move="g7g6",scores={"g7g6":.2,"b8d7":.1})}}
    native="b8d7"
    assert method.lookup(test,["?"*64]*2,native,["b8d7","g7g6"])[0]=="g7g6"
    assert method.lookup(test,["-"+"?"*63,"?"*64],native,["b8d7","g7g6"])[0]==native
    assert method.lookup(test,["?"*64]*2,native,["b8d7"])[0]==native
    return dict(parity=parity, table=table, contracts=True)


def run_origin(p,index,dest):
    origin=p["origins"][index]
    seed=origin["seed"]
    game=live.Game()
    with ExitStack() as scope:
        seats=[]
        for side,color in enumerate("wb"):
            cfg=SimpleNamespace(brain=str(ROOT/p["output"]/"brain"),engine=str(ROOT/p["stockfish"]),
                                seed=seed+side*1000000,rounds=0,role="candidate",laboratory=True,metrics=None)
            seat=live.Seat(live.CONTROL,cfg,color);scope.callback(seat.close);seats.append(seat)
        while not (outcome:=live.end(game)):
            ply=len(game.trace)
            if ply<len(origin["opening"]):
                assert seats[game.seat].gen.send("prefix "+origin["opening"][ply]) is None
            row,outcome=live.decide(game,seats)
            if outcome: break
            if ply<len(origin["opening"]):
                assert row["move"]==origin["opening"][ply]
            if (game.seat==1 and 5<=ply<=79 and row.get("decisionSource")=="search"
                    and game.clocks[1]>=12 and all(s.context is not None for s in seats)
                    and method.eligible(game.frames[-1]["black"],row["move"])):
                start=time.monotonic()
                table=forks.lab(seats[1].workers[0],f"LABEXCHANGE {row['move']} {seed} {p['seconds']}")
                charge=time.monotonic()-start
                check_table(table)
                shared.save(dest/"plan.json",table)
                live.log_game(dest,"prefix",game,dict(result="*",reason="Black exchange"))
                outcomes,records={},{}
                order=[False,True]
                random.Random(seed).shuffle(order)
                for paid in order:
                    os,r=play_arm(game,seats,row,table,charge,seed+2000000,dest,paid)
                    records["paid" if paid else "ordinary"]=r
                    outcomes.update(os)
                a,b=records["paid"],records["ordinary"]
                assert a["snapshot"]==b["snapshot"] and a["draws"]==b["draws"]
                if not any(o.get("failedSide") for o in outcomes.values()):
                    assert abs((b["afterCaptureClocks"][1]-a["afterCaptureClocks"][1])-charge)<1e-6
                    assert b["afterCaptureClocks"][0]==a["afterCaptureClocks"][0]
                shared.save(dest/"branches.json",records)
                return dict(index=index,seed=seed,enrolled=True,ply=ply,capture=row["move"],
                            charge=charge,plannedViews=len(table["entries"]), matched=bool((a["second"] or {}).get("matched")),
                            changed=a["changed"],white=a["white"],second=a["second"],outcomes=outcomes)
            outcome=live.commit(game,row)
            if outcome: break
        terminal(dest,"unforked",game,outcome)
        return dict(index=index,seed=seed,enrolled=False,outcome=outcome)


def summarize(rows,p):
    rows=sorted(rows,key=lambda x:x["index"])
    paired=[r for r in rows if r["enrolled"]]
    failures=[]
    for r in rows:
        for tag,o in r.get("outcomes",{"unforked":r.get("outcome",{})}).items():
            if o.get("failedSide"): failures.append([r["index"],tag,o["failedSide"],o["reason"]])
    pts={k:[POINTS[r["outcomes"][k]["result"]] for r in paired] for k in ("ordinary","paid","planned")}
    def contrast(ref):
        ds=[x-y for x,y in zip(pts["planned"],pts[ref])]
        if not ds: return dict(delta=None,interval=None)
        rng=random.Random(p["bootstrapSeed"])
        vals=sorted(sum(rng.choices(ds,k=len(ds)))/len(ds) for _ in range(20000))
        return dict(delta=sum(ds)/len(ds),interval=[vals[500],vals[19499]],better=sum(d>0 for d in ds),
                    worse=sum(d<0 for d in ds),tied=ds.count(0))
    comparisons={k:contrast(k) for k in ("paid","ordinary")}
    nchanged=sum(r["changed"] for r in paired)
    return dict(origins=len(rows),enrolled=len(paired),matched=sum(r["matched"] for r in paired),
                changed=nchanged,points={k:sum(v) for k,v in pts.items()},comparisons=comparisons,
                recaptured=sum(bool(r["white"] and r["white"]["recaptured"]) for r in paired),
                declinedAvailable=sum(bool(r["white"] and not r["white"]["recaptured"] and r["white"]["availableRecaptures"]) for r in paired),
                forfeits=failures,qualifies=(not failures and len(paired)>=16 and nchanged>=8 and
                                             all(c["interval"][0]>0 for c in comparisons.values())))


def run(p,path,out):
    assert forks.state()==1
    for filename,digest in (p["remoteHashes"]|p["hashes"]).items():
        assert shared.sha(ROOT/filename)==digest,filename
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    method.build(p,out)
    allocation=shared.hardware(p["resources"],len(p["origins"]))
    lanes=shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    for stage,indices in (("qualification",[0]),("forks",range(len(p["origins"])))):
        def worker(index,lane):
            folder=out/stage/str(index);folder.mkdir(parents=True,exist_ok=False)
            proc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),stage,str(index)],
                                           folder/"worker",lane,timeout=3600)
            if proc["returncode"]: raise RuntimeError((folder/"worker/stderr.txt").read_text()[-2000:])
            return dict(ok=True,row=forks.read(folder/"receipt.json"))
        def publish(entry):
            with (out/(stage+"-closed.jsonl")).open("a") as f: print(json.dumps(entry),file=f)
        rows=shared.schedule(indices,lanes,worker,publish)
        if len(rows)!=len(indices) or any(not r["ok"] for r in rows):
            shared.save(out/"failure.json",dict(stage=stage,errors=[r for r in rows if not r["ok"]]))
            raise RuntimeError("incomplete "+stage)
        if stage=="forks":
            assert sorted(r["row"]["index"] for r in rows)==list(indices)
            shared.save(out/"result.json",summarize([r["row"] for r in rows],p))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path);out=ROOT/plan["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(plan["id"]): run(plan,path,out)
    else:
        stage,index=sys.argv[2],int(sys.argv[3])
        parent.configure(plan)
        dest=out/stage/str(index)
        record=qualify(plan,dest) if stage=="qualification" else run_origin(plan,index,dest)
        shared.save(dest/"receipt.json",record)
