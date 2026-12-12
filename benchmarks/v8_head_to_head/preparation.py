"""Three allocations of one half-second from a shared live Fogitos decision."""
import copy
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v8_head_to_head import study as base, build_prepare, foreign

RIVALS = ("v7", "v4", "auxiliary")
save, read = base.save, base.read


def roster(p, contract):
    slots = 2 if contract else 24
    start = p["contractSeed"] if contract else p["forkSeed"]
    result = []
    for j, rival in enumerate(RIVALS):
        for i in range(slots):
            seed = start + 1000*j + 8*i
            order = [0, 1, 2]
            random.Random(seed).shuffle(order)
            result.append(dict(id=f"{rival}-{i:02}", opponent=rival, side=i%2,
                               turn=2 if contract else (2,4,6,8)[(i//2)%4],
                               prefixSeeds=list(range(seed,seed+(1 if contract else 4))),
                               contract=contract, order=order, stage="contracts" if contract else "forks"))
    return result


def players(p, dest, scope, spec, seed, fixed):
    native = ROOT/p["output"]/"native"
    actors = []
    for side, color in enumerate(("w","b")):
        own = side == spec["side"]
        stream = seed + side*1000000
        if own or spec["opponent"] == "v7":
            args = SimpleNamespace(role="candidate", brain=str(native/"brain"), engine=p["stockfish"],
                                   seed=stream, rounds=4 if fixed else 0, laboratory=False, metrics=None)
            seat = live.Seat(live.CONTROL, args, color)
        else:
            if spec["opponent"] == "v4":
                cmd = [sys.executable,"-I","-S","-B",str(native/"misty/launch.py"),"--metrics",
                       str((dest/f"misty-{seed}.jsonl").resolve())]
            else:
                cmd = [str(native/"auxiliary/actor"),*p["auxFlags"],"--engine",str(ROOT/p["auxEngine"])]
                if fixed:
                    cmd.extend(["--rounds","4"])
            err = scope.enter_context((dest/f"{color}-{seed}.stderr").open("x"))
            seat = foreign.ExternalSeat.start([*cmd,"--seed",str(stream)], color, err)
        actors.append(seat)
        scope.callback(seat.close)
    return actors


def enroll(game, seats, spec):
    side = spec["side"]
    for _ in range(22):
        terminal = live.end(game)
        if terminal:
            return None, terminal
        own_turn = len(game.trace)//2 + 1
        if own_turn > 10:
            return None, dict(reason="no clean decision in window")
        mover = game.seat
        row, fail = live.decide(game,seats)
        if fail:
            return None, fail
        if (mover==side and own_turn>=spec["turn"] and row["decisionSource"]=="search"
                and game.clocks[side]>3 and all(s.context is not None for s in seats)):
            return row, None
        terminal = live.commit(game,row)
        if terminal:
            return None, terminal
    raise RuntimeError("window accounting")


def branch(origin, parent, row, spec, depth, dest, index):
    side = spec["side"]
    game = copy.deepcopy(origin)
    with ExitStack() as scope:
        actors, receipts = live.clone(parent,scope)
        started = time.monotonic()
        work = lab(actors[side].workers[0],f"PREPARE {depth} {row['move']}")
        elapsed = time.monotonic()-started
        game.clocks[side] -= elapsed
        assert work["depth"]==depth and 0 <= work["remainingCredit"] <= .5
        assert work["prepareSeconds"] <= elapsed+.005 and 0<=work["prepareSeconds"]<=.60
        if depth==0: assert work["oneMenus"]==work["twoMenus"]==0
        if depth==1: assert work["twoMenus"]==0
        result = game.forfeit("Time forfeit") if game.clocks[side]<=0 else live.commit(game,row)
        start = len(origin.trace)
        if not result:
            result = live.play(game,actors,start+6 if spec["contract"] else 800)
        if result is None:
            if not spec["contract"]:raise RuntimeError("unterminated continuation")
            result=dict(result="*",reason="qualification horizon",failedSide=None)
        live.log_game(dest,f"branch-{index}-{depth}",game,result)
        if result["result"]!="*":
            audit_frames(dict(frames=game.frames,**result),800)
        own = [r for r in game.trace[start+1:] if r["side"]==live.COLORS[side]]
        assert all(0<=r.get("prepMass",0)<=1.000001 for r in own)
        assert sum(r.get("prepOrdinaryGrant",0) for r in own) <= work["remainingCredit"]+.00001
        pts={"1-0":float(side==0),"0-1":float(side==1),"1/2-1/2":.5,"*":None}[result["result"]]
        return dict(depth=depth, points=pts, outcome=result, preparation=work, charged=elapsed,
                    initialClocks=origin.clocks, signatures=receipts, sealed=row["move"],
                    nextChoices=[r["move"] for r in own[:2]], follow=[{k:r[k] for k in (
                    "move","prepHorizon","prepMass","prepMatched","prepUsedSeconds","prepOrdinaryGrant",
                    "constructionSeconds","searchSeconds","beliefSeconds","decisionSource") if k in r} for r in own[:2]])


def worker(p,dest):
    spec=read(dest/"spec.json")
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(ROOT/p["frozenExperiment"]/"model"),
        FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    attempts=[]
    for seed in spec["prefixSeeds"]:
        with ExitStack() as scope:
            parent=players(p,dest,scope,spec,seed,spec["contract"])
            game=live.Game()
            row,early=enroll(game,parent,spec)
            attempts.append(dict(seed=seed,plies=len(game.trace),early=early))
            save(dest/"enrollment.json",attempts)
            if row is None:
                if early.get("failedSide"): raise RuntimeError(f"prefix forfeit: {early}")
                continue
            live.log_game(dest,"origin",game,dict(result="*",reason="before shared sealed action"))
            save(dest/"sealed.json",row)
            arms=[]
            for i,depth in enumerate(spec["order"]):
                a=branch(game,parent,row,spec,depth,dest,i)
                if arms:
                    for k in ("signatures","sealed","initialClocks"):assert a[k]==arms[0][k],k
                arms.append(a)
                save(dest/"branches.json",arms)
            save(dest/"audited.json",dict(spec=spec,enrolled=True,attempts=attempts,arms=arms))
            return
    save(dest/"audited.json",dict(spec=spec,enrolled=False,attempts=attempts,arms=[]))


def execute(p,path,stage,lanes):
    out=ROOT/p["output"]
    specs=roster(p,stage=="contracts")
    random.Random(p["forkSeed"]).shuffle(specs)
    save(out/(stage+"-roster.json"),specs)
    def run(spec,lane):
        dest=out/stage/spec["id"];dest.mkdir(parents=True,exist_ok=False)
        save(dest/"spec.json",spec)
        receipt=base.bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"worker",dest],
             dest/"worker",lane,timeout=5400)
        if receipt["returncode"]:raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1500:])
        return dict(ok=True,row=read(dest/"audited.json"))
    def publish(item):
        with (out/(stage+"-closed.jsonl")).open("a") as f:print(json.dumps(item),file=f)
    closed=base.bank.shared.schedule(specs,lanes,run,publish)
    errors=[r for r in closed if not r["ok"]]
    if errors or len(closed)!=len(specs):
        save(out/(stage+"-failure.json"),dict(errors=errors,closed=len(closed)))
        raise RuntimeError(f"{stage} incomplete: see preserved receipts")
    return [x["row"] for x in closed]


def qualify(p,path,lanes):
    out=ROOT/p["output"]
    assert not out.exists()
    out.mkdir()
    save(out/"protocol.json",p)
    build_prepare.build(p,out)
    # Dormant data and decisions must agree with the frozen v7 release.
    parity=[]
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    for white in (True,False):
        dest=out/f"parity-{int(white)}";dest.mkdir()
        def short(binary,tag):
            log=dest/(tag+".jsonl")
            argv=base.jobs.actor(p,log,p["contractSeed"],binary,rounds=8)
            base.jobs.short_trial(p,dest,argv,white,None,1)
            r=json.loads(log.read_text())
            return {k:r[k] for k in ["move","strategy","iterations","expansions","rootWorlds","positions"]}
        pair=[short(ROOT/p["frozenExperiment"]/"brain","frozen"),short(out/"native/brain","research")]
        assert pair[0]==pair[1];parity.append(pair)
    save(out/"parity.json",parity)
    rows=execute(p,path,"contracts",lanes)
    assert all(r["enrolled"] and len(r["arms"])==3 for r in rows)
    assert all(not a["outcome"].get("failedSide") for r in rows for a in r["arms"])
    assert all(any(a["preparation"][key]>0 for r in rows for a in r["arms"] if a["depth"]==h)
               for h,key in [(1,"oneMenus"),(2,"twoMenus")])
    save(out/"qualification.json",dict(passed=True,contracts=len(rows),dormantParity=True))


def full(p,path,lanes):
    out=ROOT/p["output"]
    assert read(out/"qualification.json")["passed"] and not (out/"forks-roster.json").exists()
    for f,h in read(out/"build.json").items():assert base.digest(out/f)==h
    rows=execute(p,path,"forks",lanes)
    enrolled=[r for r in rows if r["enrolled"]]
    pairs=[{a["depth"]:a for a in r["arms"]} for r in enrolled]
    stats={}
    for d in (0,1,2):
        data=[a[d] for a in pairs]
        stats[d]=dict(points=sum(x["points"] for x in data),games=len(data),
                      forfeits=sum(bool(x["outcome"].get("failedSide")) for x in data),
                      positiveReuse=sum(any(y.get("prepMass",0)>0 for y in x["follow"]) for x in data))
    estimates={}
    for control in (0,1):
        ds=[a[2]["points"]-a[control]["points"] for a in pairs]
        estimates[str(control)]=dict(gain=mean(ds),**base.interval(ds,p["bootstrapSeed"]))
    save(out/"result.json",dict(origins=len(enrolled),attempts=sum(len(r["attempts"]) for r in rows),
                               scores=stats,twoMinus=estimates,byOpponent={o:{d:sum(a["points"] for r in enrolled
                               if r["spec"]["opponent"]==o for a in r["arms"] if a["depth"]==d) for d in (0,1,2)} for o in RIVALS}))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if sys.argv[2]=="worker":worker(p,Path(sys.argv[3]))
    else:
        with base.bank.compute_slot(p["id"]):
            for f,h in (p["hashes"]|p["remoteHashes"]).items():assert base.digest(ROOT/f)==h,f
            allocation=base.bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
            lanes=base.bank.shared.bounded.LANES=allocation["lanes"]
            qualify(p,path,lanes) if sys.argv[2]=="qualify" else full(p,path,lanes)
            save(ROOT/p["output"]/(sys.argv[2]+"-allocation.json"),allocation)
