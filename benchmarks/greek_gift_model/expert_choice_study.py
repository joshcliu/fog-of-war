"""Compare one historical expert move with one historical v7 move from identical live snapshots."""
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.build_expert_forks import build
from benchmarks.misty_thp.launch import state
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live


def read(path):
    return json.loads(path.read_bytes())


def replay_private_prefix(plan, case, binary, rounds, scope):
    game = live.Game()
    seq = [0, 0]
    previous = ["-", "-"]
    actors = []
    args = []
    receipts = []
    for side in range(2):
        config = SimpleNamespace(brain=str(binary), engine=str(ROOT/plan["stockfish"]), seed=case["futureSeeds"][0]+1000000*side,
                                 rounds=rounds, role="candidate", laboratory=False)
        workers = []
        for role in ("candidate", "standby"):
            worker = Worker(config, role, "wb"[side])
            scope.callback(worker.close)
            workers.append(worker)
        actors.append(workers)
        args.append(config)
    for ply, frame in enumerate(case["prefix"]):
        side = game.seat
        assert live.end(game) is None
        assert all(game.frames[-1][k] == frame[k] for k in ("board", "white", "black", "ply", "move"))
        assert all(abs(a-b)<.00001 for a,b in zip(frame["clocks"], game.clocks, strict=True))
        for i, name in enumerate(("white", "black")):
            game.pending[i].append(frame[name])
        seq[side] += 1
        bank = frame["clocks"][side]
        deadline = time.monotonic() + bank - min(2., bank*.25)
        request = wire(seq[side], previous[side], "-", bank, deadline, game.pending[side])
        game.wire_input[side].extend([*game.pending[side], str(bank)])
        game.pending[side].clear()
        for worker in actors[side]:
            worker.send(request)
        answers = [worker.read(deadline+15) for worker in actors[side]]
        assert all(r and r["seq"] == seq[side] for r in answers)
        legal = {m.uci() for m in live.referee.fow_moves(game.board)}
        assert all(r["choice"] == "-" or r["choice"] in legal for r in answers)
        receipts.append({k:answers[0].get(k) for k in ("choice", "positions", "iterations", "rootWorlds", "carriedWorlds", "strategy")})
        final = ply == case["ply"]
        next_clocks = case["postDecisionClocks"] if final else case["prefix"][ply+1]["clocks"]
        assert next_clocks[1-side] == frame["clocks"][1-side] and 0 <= next_clocks[side]-2 <= bank+.00001
        game.clocks[side] = next_clocks[side] - 2
        if final:
            assert side == int(case["side"] == "black") and all(case[k] in legal for k in ("native","expert"))
            assert receipts[-1]["choice"] in legal and receipts[-1]["rootWorlds"]
            # Standby has already seen this turn, but feedback is supplied only on its next turn.
            previous[side] = case["native"]
            break
        previous[side] = case["prefix"][ply+1]["move"]
        assert live.commit(game, {"move":previous[side]}) is None
    seats = []
    for side in range(2):
        seat = live.Seat(live.CONTROL, args[side], "wb"[side], actors[side], (seq[side], previous[side]))
        scope.callback(seat.close)
        seats.append(seat)
    return game, seats, receipts


def continuation(game, source, case, move, seed, out, tag, fixed):
    clone = copy.deepcopy(game)
    side = clone.seat
    with ExitStack() as scope:
        seats, signatures = live.clone(source, scope, side, move)
        probes = []
        for s,seat in enumerate(seats):
            for w,worker in enumerate(seat.workers):
                stream = seed + 2*s + w
                received = lab(worker, f"LABSTREAM {stream}")
                assert received["seed"] == stream
                probes.append(received["next"])
        assert seats[side].context[1] == move
        assert live.commit(clone, {"move":move}) is None
        start = len(clone.trace)
        assert all(abs(x-y)<.00001 for x,y in zip(clone.clocks, case["postDecisionClocks"], strict=True))
        result = live.play(clone, seats, start+2)
        if len(clone.trace) == start+2 and not (result and result.get("failedSide")):
            # The standby consumes every private message. A busy primary can still be
            # queued behind a deadline in ordinary play, so inspect it only if idle.
            workers = seats[side].workers if seats[side].context is not None else seats[side].workers[1:]
            assert all(lab(worker, "LABACTUAL") == {"actual":move} for worker in workers)
        if result is None:
            result = live.play(clone, seats, start+4 if fixed else 800)
        if result is None:
            assert fixed and len(clone.trace) == start+4
            result = dict(result="*", reason="fixed-work qualification")
        live.log_game(out, tag, clone, result)
        if not fixed:
            assert result["result"] in ("1-0","0-1","1/2-1/2")
            audit_frames(dict(frames=clone.frames, **result), 800)
        return dict(outcome=result, snapshot=signatures, probes=probes, postDecisionClocks=clone.frames[start]["clocks"],
                    moves=[r["move"] for r in clone.trace[start:]] if fixed else None)


def worker(plan, case, index, fixed, dest):
    frozen = ROOT / plan["frozenExperiment"]
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(frozen/"model"),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=str(ROOT/plan["modelPython"]), OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    if fixed:
        with ExitStack() as scope:
            _, _, expected = replay_private_prefix(plan, case, frozen/"brain", 8, scope)
    with ExitStack() as scope:
        g, seats, prefix = replay_private_prefix(plan, case, ROOT/plan["output"]/"brain", 8 if fixed else 0, scope)
        if fixed:
            assert prefix == expected, "laboratory vs release prefix parity"
        shared.save(dest/"endpoint.json", dict(id=case["id"], ply=case["ply"], prefix=prefix,
                    agreesWithArchived=prefix[-1]["choice"]==case["native"], preIncrementClocks=g.clocks))
        pairs = []
        for rep, registered in enumerate(case["futureSeeds"][:1] if fixed else case["futureSeeds"]):
            seed = 2472190000 + 4*index if fixed else registered
            order = ["native","expert"]
            random.Random(seed).shuffle(order)
            arms = {}
            for tag in order:
                move = case["expert"] if fixed else case[tag]
                arms[tag] = continuation(g, seats, case, move, seed, dest, f"r{rep}-{tag}", fixed)
            a,b = arms["native"],arms["expert"]
            for key in ("probes","postDecisionClocks"):
                assert a[key]==b[key]
            for x,y in zip(a["snapshot"], b["snapshot"], strict=True):
                assert x["seq"]==y["seq"] and x["workers"]==y["workers"]
            if fixed:
                assert a["moves"]==b["moves"] and a["outcome"]==b["outcome"] and not a["outcome"].get("failedSide")
            shared.save(dest / f"pair-{rep}.json", dict(seed=seed, arms=arms))
            pairs.append({tag:arm["outcome"] for tag,arm in arms.items()})
        return dict(id=case["id"], side=case["side"], pairs=pairs, agreesWithArchived=prefix[-1]["choice"]==case["native"])


def summarize(rows):
    deltas = {"white": [], "black": []}
    points = {"native": 0., "expert": 0.}
    forfeits = []
    for row in rows:
        side = row["side"]
        gains = []
        for pair in row["pairs"]:
            returns = {}
            for arm, result in pair.items():
                if result.get("failedSide"):
                    forfeits.append(dict(id=row["id"], arm=arm, outcome=result))
                score = .5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(side=="white"))
                points[arm] += score
                returns[arm] = score
            gains.append(returns["expert"]-returns["native"])
        assert len(gains)==2
        deltas[side].append(mean(gains))
    assert all(len(v)==12 for v in deltas.values())
    rng = random.Random(2472171251)
    boot = sorted(mean(rng.choices(deltas["white"],k=12) + rng.choices(deltas["black"],k=12)) for _ in range(4000))
    gain = mean(deltas["white"]+deltas["black"])
    by_color = {k:mean(v) for k,v in deltas.items()}
    return dict(status="complete", points=points, games=96, forfeits=forfeits, byColor=by_color, gain=gain,
                interval=[boot[99],boot[3899]], agreement=sum(r["agreesWithArchived"] for r in rows),
                advance=not forfeits and gain>=.08 and boot[99]>0 and min(by_color.values())>0)


def run(plan, path, cases):
    assert state()==1 and len(cases)==24
    for name, pin in (plan["hashes"] | plan["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==pin, name
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build(ROOT/plan["frozenExperiment"]/"sources",out)
    shared.save(out/"build.json",dict(brain=shared.sha(out/"brain"),sources={p.name:shared.sha(p) for p in (out/"sources").iterdir()}))
    allocation = shared.hardware(plan["resources"],24)
    shared.save(out/"allocation.json",allocation)
    lanes = shared.bounded.LANES = allocation["lanes"]
    for stage, ids in (("qualification",[0,1]),("forks",list(range(24)))):
        def one(i, lane):
            dest = out/stage/str(i)
            dest.mkdir(parents=True)
            receipt = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,stage,str(i)],dest/"worker",lane,timeout=3600)
            if receipt["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1300:])
            return dict(ok=True,row=read(dest/"receipt.json"))
        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(row),file=stream)
        closed = shared.schedule(ids,lanes,one,publish)
        errors = [r for r in closed if not r["ok"]]
        if errors or len(closed)!=len(ids):
            shared.save(out/"result.json",dict(status="execution failure",stage=stage,errors=errors,closed=len(closed)))
            raise RuntimeError("Incomplete "+stage)
        if stage=="forks":
            shared.save(out/"result.json",summarize([r["row"] for r in closed]))


if __name__=="__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    roster = read(ROOT/plan["roster"])
    assert roster["protocolHash"] == shared.sha(ROOT/plan["design"])
    if len(sys.argv)==2:
        with compute_slot("Compare expert and native moves on the same live v7 positions"):
            run(plan,path,roster["cases"])
    else:
        stage,index=sys.argv[2],int(sys.argv[3])
        assert stage in ("qualification","forks")
        dest=ROOT/plan["output"]/stage/str(index)
        shared.save(dest/"receipt.json",worker(plan,roster["cases"][index],index,stage=="qualification",dest))
