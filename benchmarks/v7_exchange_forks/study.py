"""Rebuild each private prefix once, clone both seats before the focal turn."""
from collections import Counter
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.v7_exchange_forks.build import build
from benchmarks.v7_exchange_forks.register import PLAN, HERE

live,shared=forks.live,forks.shared
read=forks.read
ARMS=("ordinary","exchange")


def restore(plan, case, binary, rounds, scope):
    game=live.Game()
    seeds=case["seed"]
    seats=[]
    for s in range(2):
        config=SimpleNamespace(brain=str(binary),engine=str(ROOT/plan["stockfish"]),seed=seeds+1000000*s,
                               rounds=rounds,role="candidate",laboratory=False,metrics=None)
        seat=live.Seat(live.CONTROL,config,"wb"[s])
        seats.append(seat)
        scope.callback(seat.close)
    # Replay accepted private histories, independent of either worker's proposal.
    # Keep the supervisor's next feedback consistent with the archived move.
    previous=["-","-"]
    seq=[0,0]
    receipts=[]
    for ply,after in enumerate(case["prefix"][1:]):
        before=case["prefix"][ply]
        assert live.end(game) is None and game.frames[-1]==before
        s=game.seat
        bank=game.clocks[s]
        for i in range(2):
            game.pending[i].append(live.referee.observation(game.board,i==0))
        seq[s]+=1
        deadline=time.monotonic()+bank-min(2.,bank*.25)
        packet=forks.wire(seq[s],previous[s],"-",bank,deadline,game.pending[s])
        game.wire_input[s].extend([*game.pending[s],str(bank)])
        game.pending[s].clear()
        for worker in seats[s].workers:
            worker.send(packet)
        answers=[w.read(deadline+15) for w in seats[s].workers]
        assert all(a and a["seq"]==seq[s] for a in answers)
        receipts.append({k:answers[0].get(k) for k in ("choice","positions","iterations","rootWorlds","carriedWorlds","strategy")})
        previous[s]=after["move"]
        assert after["clocks"][1-s]==before["clocks"][1-s]
        assert 0<after["clocks"][s]<=bank+2.001
        game.clocks[s]=after["clocks"][s]-2
        assert live.commit(game,{"move":previous[s]}) is None
        assert all(game.frames[-1][k]==after[k] for k in ("board","white","black","move","ply"))
        assert abs(game.clocks[s]-after["clocks"][s])<1e-6
        game.clocks[:]=after["clocks"]
        game.frames[-1]["clocks"]=game.clocks.copy()
    for s,seat in enumerate(seats):
        # clone() uses this context to initialize its own supervisor generator.
        seat.context=(seq[s],previous[s])
    assert game.frames[-1]==case["prefix"][-1] and len(game.trace)==case["ply"]
    return game,seats,receipts


def one(plan,case,out,fixed):
    parent=ROOT/plan["frozenExperiment"]
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(parent/"model"),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(ROOT/plan["modelPython"]),
                      OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    if fixed:
        with ExitStack() as scope:
            _,_,expected=restore(plan,case,parent/"brain",8,scope)
    with ExitStack() as scope:
        source,seats,prefix=restore(plan,case,ROOT/plan["output"]/"brain",8 if fixed else 0,scope)
        if fixed:
            assert prefix==expected, "fixed-work prefix differs from frozen v7"
        shared.save(out/"prefix.json",dict(id=case["id"],clocks=source.clocks,receipts=prefix))
        order=list(ARMS)
        random.Random(case["seed"]+3).shuffle(order)
        branches={}
        s=source.seat
        assert s==int(case["side"]=="black")
        for arm in order:
            game=copy.deepcopy(source)
            with ExitStack() as children:
                players,sigs=live.clone(seats,children)
                probes=[forks.lab(worker,"LABSTREAM "+str(case["seed"]+4+i*2+j))
                        for i,seat in enumerate(players) for j,worker in enumerate(seat.workers)]
                if arm=="exchange" and not fixed:
                    assert forks.lab(players[s].workers[0],"LABVERIFYEXCHANGE")=={"armed":True}
                clocks=game.clocks.copy()
                start=len(game.trace)
                outcome=live.play(game,players,start+4 if fixed else 800)
                if fixed and outcome is None:
                    outcome=dict(result="*",reason="fixed-work fixture",failedSide=None)
                assert outcome is not None
                live.log_game(out,arm,game,outcome)
                if not fixed:
                    forks.audit_frames(dict(frames=game.frames,**outcome),800)
                trace=game.trace[start:]
                focal=trace[0] if trace else {}
                assert not any("exchangeArmed" in row for row in trace[1:])
                if arm=="ordinary":
                    assert "exchangeArmed" not in focal
                branches[arm]=dict(snapshot=sigs,probes=probes,clocks=clocks,focal=focal,outcome=outcome,
                    moves=[t["move"] for t in trace] if fixed else None,
                    score=.5 if outcome["result"]=="1/2-1/2" else float((outcome["result"]=="1-0")==(s==0)))
        a,b=(branches[k] for k in ARMS)
        for field in ("snapshot","probes","clocks"):
            assert a[field]==b[field],field
        if fixed:
            assert a["outcome"]==b["outcome"] and not a["outcome"]["failedSide"] and a["moves"]==b["moves"]
        return dict(id=case["id"],side=case["side"],illustration=case["illustration"],seed=case["seed"],
                    archived=case["archived"],order=order,branches=branches)


def report(rows,plan):
    field=sorted((r for r in rows if not r["illustration"]),key=lambda r:r["id"])
    assert len(rows)==len(set(r["id"] for r in rows))==26 and len(field)==24
    pairs=[(r["branches"]["ordinary"]["score"],r["branches"]["exchange"]["score"]) for r in field]
    by_side=[[r["branches"]["exchange"]["score"]-r["branches"]["ordinary"]["score"] for r in field if r["side"]==s] for s in ("white","black")]
    rng=random.Random(plan["bootstrapSeed"])
    draws=sorted(sum(sum(rng.choices(v,k=len(v))) for v in by_side)/24 for _ in range(20000))
    return dict(status="complete",pairs=24,points={k:sum(p[i] for p in pairs) for i,k in enumerate(ARMS)},
        paired95=[draws[499],draws[19499]],transitions={str(pair):n for pair,n in Counter(pairs).items()},
        changed=sum(r["branches"]["ordinary"]["focal"].get("move")!=r["branches"]["exchange"]["focal"].get("move") for r in field),
        completedAny=sum(r["branches"]["exchange"]["focal"].get("exchangeCompleted",0)>0 for r in field),
        forfeits=[(r["id"],arm,b["outcome"]) for r in rows for arm,b in r["branches"].items() if b["outcome"].get("failedSide")],
        illustrations={r["id"]:{k:dict(move=b["focal"].get("move"),score=b["score"]) for k,b in r["branches"].items()} for r in rows if r["illustration"]})


def run(plan, cases, out):
    assert forks.state()==1
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==pin,name
    out.mkdir(exist_ok=False)
    shutil.copyfile(PLAN,out/"protocol.json")
    build(ROOT/plan["laboratory"],out)
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",str(out/"sources"),str(HERE/"contract.cpp"),"-o",str(out/"contract")],check=True)
    contract=subprocess.check_output([out/"contract"],text=True).strip()
    shared.save(out/"build.json",dict(binary=shared.sha(out/"brain"),contract=contract))
    allocation=shared.hardware(plan["resources"],len(cases))
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    for stage,ids in (("qualification",[0,12]),("forks",list(range(len(cases))))):
        def worker(i,lane):
            dest=out/stage/str(i)
            dest.mkdir(parents=True,exist_ok=False)
            rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,stage,str(i)],dest/"worker",lane,timeout=3600)
            if rec["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1700:])
            return dict(ok=True,row=read(dest/"receipt.json"))
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(row),file=stream)
        completed=shared.schedule(ids,lanes,worker,publish)
        if not all(r["ok"] for r in completed) or len(completed)!=len(ids):
            shared.save(out/"failure.json",dict(stage=stage,errors=[r for r in completed if not r["ok"]]))
            raise RuntimeError("incomplete "+stage)
        if stage=="forks":
            shared.save(out/"result.json",report([r["row"] for r in completed],plan))


if __name__=="__main__":
    plan=read(PLAN)
    cases=read(ROOT/plan["roster"])["cases"]
    out=ROOT/plan["output"]
    if len(sys.argv)==1:
        with forks.compute_slot(plan["id"]):
            run(plan,cases,out)
    else:
        stage,index=sys.argv[1],int(sys.argv[2])
        assert stage in ("qualification","forks")
        dest=out/stage/str(index)
        shared.save(dest/"receipt.json",one(plan,cases[index],dest,stage=="qualification"))

