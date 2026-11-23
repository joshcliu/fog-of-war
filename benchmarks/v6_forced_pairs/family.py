"""One ordinary native decision, with the paid-for search shared by every arm."""
import copy
import hashlib
import json
import math
import random
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.v6_live_forks import family as live


def lab(worker, command):
    if worker.stopped or worker.buf:
        raise RuntimeError("lab command on a non-quiescent worker")
    worker.send((command + "\n").encode())
    result = worker.read(time.monotonic() + 30)
    if result is None:
        raise RuntimeError("lab worker acknowledgement timed out")
    return result


def opening_key(moves):
    if len(moves) < 8:
        raise ValueError("opening requires eight completed plies")
    return hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()


def seats_for(p, spec, seed, scope, fixed):
    seats = []
    for i, side in enumerate(("w", "b")):
        args = SimpleNamespace(brain=str(Path(p["output"]) / "brain"),
                               role="candidate" if i == spec["side"] else spec["opponent"],
                               seed=seed + 1000000*i, engine=p["stockfish"],
                               rounds=4 if fixed else 0, laboratory=False, metrics=None)
        seat = live.Seat(live.CONTROL, args, side)
        scope.callback(seat.close)
        seats.append(seat)
    return seats


def choose_origin(p, spec, seed, seats, fixed):
    g = live.Game()
    counts = []
    for ply in range(spec["lastPly"] + 1):
        result = live.end(g)
        if result:
            return None, dict(reason="terminal", outcome=result, ply=ply, skipped=counts)
        focal_turn = g.seat == spec["side"] and ply >= spec["firstPly"]
        armed = focal_turn and all(s.context is not None for s in seats)
        if armed:
            if fixed and not counts:
                live.qualify_release(p, g, seats)
            assert lab(seats[g.seat].workers[0], "LABPAIR") == {"armed": True}
        row, failure = live.decide(g, seats)
        if failure:
            return None, dict(reason="prefix forfeit", outcome=failure, ply=ply, skipped=counts)
        if focal_turn and armed and row["decisionSource"] == "search" and row.get("pairAlternative") and all(s.context is not None for s in seats):
            a, b = row["move"], row["pairAlternative"]
            legal = {move.uci() for move in live.referee.fow_moves(g.board)}
            if a == b or a not in legal or b not in legal:
                raise RuntimeError("invalid action pair from native information set")
            key = "fixed-work-" + str(seed) if fixed else opening_key([r["move"] for r in g.trace])
            return (g, row), dict(opening=key, seed=seed, ply=ply, skipped=counts)
        if focal_turn:
            counts.append(dict(ply=ply, source=row["decisionSource"], armed=armed))
        failure = live.commit(g, row)
        if failure:
            return None, dict(reason="prefix forfeit", outcome=failure, ply=ply, skipped=counts)
    return None, dict(reason="window exhausted", skipped=counts)


def play_arm(seats, g, row, side, action, seed, output, tag, fixed):
    game = copy.deepcopy(g)
    with ExitStack() as scope:
        actors, receipts = live.clone(seats, scope, side, action)
        probes = []
        for seat_id, seat in enumerate(actors):
            for worker_id, worker in enumerate(seat.workers):
                stream = seed + 2*seat_id + worker_id
                reply = lab(worker, f"LABSTREAM {stream}")
                assert reply["seed"] == stream
                probes.append(reply["next"])
        assert game.clocks == g.clocks and actors[side].context[1] == action
        failure = live.commit(game, row, action)
        assert failure is None
        start = len(game.trace)
        # Fixed-work fixtures inspect both workers after they next consume the
        # focal move. A terminal here makes the fixture unsuitable for qualification.
        if fixed:
            result = live.play(game, actors, start + 2)
            assert result is None
            feedback = [lab(worker, "LABACTUAL") for worker in actors[side].workers]
            assert feedback == [{"actual": action}] * len(feedback)
            result = live.play(game, actors, start + 4) or {"result": "*", "reason": "fixed-work fixture"}
        else:
            result = live.play(game, actors)
            if result["result"] not in ("1-0", "0-1", "1/2-1/2"):
                raise RuntimeError(f"missing terminal result: {result}")
        live.log_game(output, tag, game, result)
        if not fixed:
            audit_frames(dict(frames=game.frames, **result), 800)
        return dict(outcome=result, probes=probes, snapshot=receipts, startClocks=g.clocks.copy(),
                    plies=len(game.trace)-start, moves=[r["move"] for r in game.trace[start:]] if fixed else None)


def experiment(spec, p, seats, origin, row, dest, fixed):
    side = spec["side"]
    a, b = row["move"], row["pairAlternative"]
    pairs = []
    for rep, seed in enumerate(spec["futureSeeds"]):
        if fixed:
            # Two copies must agree on a forced native move AND on an alternative.
            actions = {"a": a if rep == 0 else b, "b": a if rep == 0 else b}
        else:
            actions = {"a": a, "b": a if spec["stage"] == "control" else b}
        tags = list(actions)
        random.Random(seed).shuffle(tags)
        arms = {tag:play_arm(seats, origin, row, side, actions[tag], seed, dest, f"r{rep}-{tag}", fixed)
                for tag in tags}
        for field in ("probes", "startClocks"):
            assert arms["a"][field] == arms["b"][field], field
        for left, right in zip(arms["a"]["snapshot"], arms["b"]["snapshot"], strict=True):
            assert left["workers"] == right["workers"] and left["seq"] == right["seq"]
        if fixed:
            assert arms["a"]["moves"] == arms["b"]["moves"]
        if pairs:
            assert all(old["a"]["probes"] != arms["a"]["probes"] for old in pairs)
        shared.save(dest / f"pair-{rep}.json", dict(seed=seed, actions=actions, order=tags, arms=arms))
        pairs.append(arms)
    return [{arm:pair[arm]["outcome"] for arm in ("a","b")} for pair in pairs]


def run(p, spec, dest):
    fixed = spec["stage"] == "qualification"
    attempts = []
    for seed in spec["prefixSeeds"]:
        with ExitStack() as scope:
            seats = seats_for(p, spec, seed, scope, fixed)
            decision, record = choose_origin(p, spec, seed, seats, fixed)
            attempts.append(record)
            if decision is not None and not fixed:
                key = record["opening"]
                if key in p["excludedOpenings"]:
                    record["reason"] = "excluded development opening"
                else:
                    claim = Path(p["output"]) / "openings" / key
                    try:
                        with claim.open("x") as file:
                            json.dump({"slot":spec["id"], "seed":seed}, file)
                    except FileExistsError:
                        record["reason"] = "duplicate eight-ply opening"
            shared.save(dest / "enrollment.json", attempts)
            if decision is None or "reason" in record:
                continue
            origin, row = decision
            live.log_game(dest, "prefix", origin, {"result":"*", "reason":"enrolled private decision"})
            roots = lab(seats[spec["side"]].workers[0], "LABROOTS")["roots"]
            assert len(roots) == row["rootWorlds"] and all(math.isfinite(w) and w >= 0 for _,w in roots)
            shared.save(dest / "decision.json", dict(row=row, clocks=origin.clocks, ply=len(origin.trace),
                        privateWire=origin.wire_input[spec["side"]], weightedSearchRoots=roots,
                        ownMoves=[r["move"] for r in origin.trace[spec["side"]::2]]))
            pairs = experiment(spec, p, seats, origin, row, dest, fixed)
            return dict(ok=True, spec=spec, enrolled=True, opening=record["opening"], pairs=pairs)
    return dict(ok=not fixed, spec=spec, enrolled=False, attempts=attempts)
