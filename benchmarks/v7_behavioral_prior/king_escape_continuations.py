"""Measure whether the unique immediate escape can still earn points in a selected v7 game."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import copy
import gzip
import json
from pathlib import Path

from benchmarks.greek_gift_model.escape_continuations import prepare_engine
from benchmarks.greek_gift_model.expert_choice_study import audit_frames, live, replay_private_prefix
from benchmarks.v7_behavioral_prior.field_review import OUT
from benchmarks.v7_opening_clocks import prepared_reply_study as base


PLAN = Path(__file__).with_name("king_escape_protocol.json")


def run_seed(seed, plan, frames, expected, binary, dest):
    folder = dest / str(seed)
    folder.mkdir()
    ply = plan["ply"]
    alternative, original = plan["alternative"], plan["original"]
    case = dict(side="black", ply=ply, prefix=frames[:ply+1], postDecisionClocks=frames[ply+1]["clocks"],
                futureSeeds=[seed], native=alternative, expert=original)
    with ExitStack() as scope:
        game, seats, decisions = replay_private_prefix({"stockfish": str(base.ENGINE)}, case, binary, 0, scope)
        assert [d["positions"] for d in decisions] == expected
        assert decisions[-1]["positions"] == 19 and seats[game.seat].context[1] == alternative
        historical = copy.deepcopy(game)
        assert live.commit(historical, {"move": original}) is None
        defeat = live.end(historical)
        assert defeat == dict(result="1-0", reason="King capturable", failedSide=None)
        audit_frames(dict(frames=historical.frames, **defeat), 800)
        assert live.commit(game, {"move": alternative}) is None and live.end(game) is None
        assert all(abs(a-b) < 1e-5 for a,b in zip(game.clocks, case["postDecisionClocks"], strict=True))
        base.save(folder/"prefix.json", dict(choices=decisions, clocks=game.clocks, original=defeat))
        outcome = live.play(game, seats, 800)
        if outcome is None:
            raise RuntimeError("Research horizon reached")
        live.log_game(folder, "continuation", game, outcome)
        audit_frames(dict(frames=game.frames, **outcome), 800)
        score = {"1-0": 0, "0-1": 1, "1/2-1/2": .5}[outcome["result"]]
        row = dict(seed=seed, points=score, recommendation=decisions[-1]["choice"],
                   extraPlies=len(game.trace)-ply-1, **outcome)
        base.save(folder/"score.json", row)
        return row


def main():
    plan = base.read(PLAN)
    directory = OUT/"match"/plan["origin"]
    path = directory/"replay.json.gz"
    assert base.hash_file(path) == plan["replayHash"]
    assert base.hash_file(OUT/"ending-beliefs/result.json") == plan["beliefAuditHash"]
    with gzip.open(path, "rt") as stream:
        replay = json.load(stream)
    frames = replay["frames"]
    assert frames[-1]["ply"] == plan["ply"]+1 and frames[-1]["move"] == plan["original"]
    positions = {}
    for color in ("white", "black"):
        with gzip.open(directory/(color + ".jsonl.gz"), "rt") as stream:
            positions[color] = [row["positions"] for row in map(json.loads, stream) if row["decisionSource"] == "search"]
    expected = [positions[("white","black")[ply%2]][ply//2] for ply in range(plan["ply"]+1)]
    binary, pins = prepare_engine()
    dest = OUT.parent/plan["id"]
    dest.mkdir(exist_ok=False)
    base.save(dest/"manifest.json", dict(protocol=base.hash_file(PLAN), driver=base.hash_file(Path(__file__)), engine=pins))
    with ThreadPoolExecutor(max_workers=plan["lanes"]) as pool:
        jobs = [pool.submit(run_seed, seed, plan, frames, expected, binary, dest) for seed in plan["seeds"]]
        rows = [job.result() for job in jobs]
    result = dict(rows=rows, points=sum(r["points"] for r in rows), failures=[r for r in rows if r["failedSide"]])
    base.save(dest/"result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    with base.compute_slot(base.read(PLAN)["id"]):
        main()
