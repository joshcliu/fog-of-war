"""Paired action interventions with both players restricted to their own observations."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import selectors
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import Bot, FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.belief_value.data import read, save
from benchmarks.continual_search.startup_admission import startup_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.misty_validation.contracts import command_for


class ResolveActor(Actor):
    def __init__(self, command, side, folder, admission):
        self.proc = None
        self.folder = folder
        folder.mkdir(exist_ok=False)
        self.log = (folder / "private-rpc.jsonl").open("x")
        self.err = (folder / "stderr.txt").open("x")
        self.selector = selectors.DefaultSelector()
        save(folder / "command.json", command)
        try:
            with startup_slot(admission, 2, folder / "startup.jsonl", side):
                self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=self.err, text=True, bufsize=1, cwd=folder)
                self.selector.register(self.proc.stdout, selectors.EVENT_READ)
                self.send(dict(side=side))
                ready = self.read(15.)
                assert ready["ready"] and ready["pid"] == self.proc.pid
        except BaseException:
            self.close()
            raise


def position(plan, case):
    folder = ROOT / plan["discovery"] / case["id"]
    prefix = read(folder / "prefix.json")
    private = {s: read(folder / (s+"-private.json")) for s in ("white", "black")}
    board = FowBoard()
    repetitions = Counter({position_key(board): 1})
    clocks = [180., 180.]
    assert len(prefix) == case["ply"]
    for ply in range(case["ply"] + 1):
        for side, data in private.items():
            assert data["observations"][ply] == observation(board, side == "white")
            assert data["side"] == side and len(data["observations"]) == case["ply"] + 1
        if ply < len(prefix):
            move, elapsed = prefix[ply]["move"], prefix[ply]["elapsed"]
            who = int(not board.turn)
            assert move == private[("white", "black")[who]]["ownMoves"][str(ply)]
            assert move in {m.uci() for m in fow_moves(board)} and 0 <= elapsed < clocks[who]
            clocks[who] += 2.-elapsed
            board.push_uci(move)
            repetitions[position_key(board)] += 1
    assert outcome(board, repetitions) is None and board.turn == (case["side"]=="white")
    for clock, data in zip(clocks, private.values(), strict=True):
        assert abs(data["clock"] - clock) < 1e-6
    return board, repetitions, clocks, private


def qualify_resolve(plan, folder, admission):
    """Check original wire and private RPC on a held-aside starting position."""
    roster=read(ROOT/plan["rosterPlan"])
    manifest=read(ROOT/roster["manifest"])
    board=FowBoard()
    view=observation(board,True)
    menu=sorted(m.uci() for m in fow_moves(board))
    seed=2111561000
    original=command_for(ROOT/roster["opponentCheckout"], roster["bots"]["misty-resolve"],
                         manifest,seed,folder/"reference.jsonl")
    bot=Bot(original,True,180.,2.)
    try:
        bot.observe(view,0)
        official,_=bot.move(180.)
    finally:
        bot.close()
    actor=ResolveActor([original[0],"-I","-B",str(ROOT/"benchmarks/correction_returns/resolve_actor.py"),*original[1:-1],
                        str(folder/"rpc-metrics.jsonl")],"white",folder/"actor",admission)
    try:
        restored=actor.call(dict(op="restore",ownMoves={},observations=[view],seconds=120.),125.)
        assert restored["complete"] and restored["observation"]==view and restored["legal"]==menu
        reply=actor.call(dict(op="play",clock=180.,increment=2.,iterations=None),9.)
        reference=json.loads((folder/"reference.jsonl").read_text().splitlines()[-1])
        for key in ("move","digest","ply","currentWorlds","source","roots"):
            assert reply["row"][key]==reference[key],f"Historical actor parity: {key}"
        assert reply["move"]==official and official in menu
        save(folder/"parity.json",dict(move=official,source=reference["source"],digest=reference["digest"],
                                       seed=seed,checkedFields=["move","digest","ply","currentWorlds","source","roots"]))
    finally:
        actor.close()


def run(plan, case, job, folder):
    board, reps, clocks, private = position(plan, case)
    acting = board.turn
    roster = read(ROOT / plan["rosterPlan"])
    manifest = read(ROOT / roster["manifest"])
    admission = ROOT / plan["output"] / "startup-slots"
    receipts = {}
    log = []
    with ExitStack() as stack:
        actors = {}
        for seat in (True, False):
            side = "white" if seat else "black"
            seed = job["seed"] + int(not seat)
            if seat == acting or job["opponent"] == "release":
                actor = Actor(dict(python=plan["nativePython"], payload=plan["payload"]),
                              side, seed, folder / side, admission)
            else:
                args = command_for(ROOT / roster["opponentCheckout"], roster["bots"]["misty-resolve"],
                                   manifest, seed, folder / side / "metrics.jsonl")
                actor = ResolveActor([args[0], "-I", "-B", str(ROOT / "benchmarks/correction_returns/resolve_actor.py"),
                                      *args[1:]], side, folder / side, admission)
            actors[seat] = actor
            stack.callback(actor.close)
            inputs = {k: private[side][k] for k in ("observations", "ownMoves")}
            state = actor.call(dict(op="restore", seconds=120., **inputs), 125.)
            assert state["complete"] and state["transcriptSha256"] == digest(inputs)
            assert state["observation"] == observation(board, seat) and state["ply"] == state["endpoint"] == case["ply"]
            receipts[side] = dict(history=digest(inputs), updates=digest(state["updates"]), worlds=state["worlds"])
        while True:
            terminal = outcome(board, reps)
            if terminal or len(log) == plan["maxSuffixPlies"]:
                return dict(status="complete" if terminal else "censored", result=terminal[0] if terminal else "*",
                            reason=terminal[1] if terminal else "suffix ply limit", job=job, receipt=receipts,
                            plies=len(log), clocks=clocks)
            seat = board.turn
            i = int(not seat)
            legal = sorted(m.uci() for m in fow_moves(board))
            if log:
                for color, actor in actors.items():
                    actor.call(dict(op="observe", observation=observation(board, color)))
                start = time.monotonic()
                response = actors[seat].call(dict(op="play", clock=clocks[i], increment=2., iterations=None),
                                             min(9., clocks[i]+.35))
                elapsed = time.monotonic()-start
                row = response["row"]
                assert elapsed <= row["budgetSeconds"] + .35 and not str(row["error"] or "").startswith("search integrity:")
                assert response["observation"] == observation(board, seat) and response["legal"] == legal
                assert response["ply"] == case["ply"] + len(log)
                move = response["move"]
                source = row["source"]
            else:
                move = case["actions"][job["action"]]
                assert actors[seat].call(dict(op="force", move=move))["forced"] == move
                elapsed, source = case["rootSeconds"], "forced"
            assert move in legal and 0 <= elapsed < clocks[i]
            clocks[i] += 2.-elapsed
            board.push_uci(move)
            reps[position_key(board)] += 1
            event = dict(move=move, elapsed=elapsed, source=source, clocks=list(clocks))
            log.append(event)
            with (folder / "moves.jsonl").open("a") as stream:
                stream.write(json.dumps(event)+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("plan", type=Path)
    p.add_argument("index", type=int)
    args = p.parse_args()
    plan = read(args.plan)
    job = plan["jobs"][args.index]
    assert job["index"] == args.index
    folder = ROOT / plan["output"] / f"branch-{args.index:04d}"
    save(folder / "result.json", run(plan, plan["cases"][str(job["parent"])], job, folder))
