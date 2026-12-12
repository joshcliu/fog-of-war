"""Check the candidate's private commit hook independently of the live Linux branches."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns import survival_actor
from benchmarks.misty_deadline_contract.adapter import Controller as Release
from benchmarks.private_openings.survival_parents import alternative
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/local-survival-actor-replay-2026-11-14-v1.json"


class Echo:
    """Returns the real archived parent decision without rerunning that search."""
    def __init__(self, side):
        self.side = side
        self.history = ObservationTracker(side)
        self.own = None

    def play(self, observations, clock, increment, fixed_iterations=None):
        for view in observations:
            self.history.observe(view)
        move = chess.Move.from_uci(self.row["move"])
        snapshot = SimpleNamespace(**self.row["snapshot"])
        self.enum = SimpleNamespace(snapshot=snapshot)
        self.decision = (snapshot, move.uci())
        self.own = move
        self.returned_at = time.perf_counter()
        return move, dict(self.row)


def file_rows():
    roots = ROOT / "results"
    opening = roots / "sketch5-private-openings-2026-11-14-v1"
    streaming = roots / "sketch5-recovery-confirmation-2026-11-13-v1"
    for game in read(opening / "protocol.json")["games"]:
        if game["stage"] == "population":
            directory = opening / game["id"] / "game"
            yield "discovery", directory, directory / "candidate.jsonl", game["opponent"]
    for directory in sorted(streaming.glob("confirmation-*/game")):
        yield "discovery", directory, directory / "opponent-metrics.jsonl", "streaming-recovery"
    for name in read(ROOT / read(PLAN)["otherArchive"])["gameFolders"]:
        directory = ROOT / name
        yield "separateRoster", directory, directory / "candidate.jsonl", read(directory / "spec.json")["opponent"]


def check_following_observation(actor, before, chosen):
    # Exercise the release's actual pending-action consumer on a hypothetical
    # successor. No observation from the archived (different) move is used.
    board = before.copy(stack=False)
    board.push(chosen)
    next_view = observation(board, actor.side)
    received = []
    class NextHistory:
        ply = len(before.move_stack)

        def accept(self, text):
            self.ply += 1
            return text

    actor.history = NextHistory()
    actor.strategy = SimpleNamespace(observe_own_move=lambda m, v: received.append((m, v)))
    Release.accept(actor, [next_view])
    assert received == [(chosen, next_view)] and actor.own is None


def first_step(folder, row):
    frames = read(folder / "replay.json")["frames"]
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    for frame in frames[1:row["ply"] + 1]:
        board.push_uci(frame["move"])
        reps[position_key(board)] += 1
    side = board.turn
    assert outcome(board, reps) is None and frames[row["ply"] + 1]["move"] == row["original"]
    labels = []
    for move in (row["original"], row["alternative"]):
        board.push_uci(move)
        key = position_key(board)
        reps[key] += 1
        ending = outcome(board, reps)
        labels.append("live" if ending is None else "draw" if ending[0] == "1/2-1/2"
                      else "win" if (ending[0] == "1-0") == side else "loss")
        reps[key] -= 1
        board.pop()
    return labels


def controls(row, actor_type, views, side):
    def test(search, clock=180., illegal=False):
        actor = actor_type(side)
        actor.row = search
        if illegal:
            actor.history.legal_moves = lambda: []
        move, record = actor.play(views, clock, 2.)
        assert move.uci() == row["move"] and actor.own == move
        return record.get("survivalChoice", {})
    for source in ("search_checkpoint", "book", "emergency"):
        assert not test(dict(row, source=source))
    assert not test(dict(row, kingGuard={}))
    assert not test(dict(row, error="stale"))
    assert not test(dict(row, digest="other"))
    assert test(row, clock=.001)["reason"] == "clock reserve"
    assert test(row, illegal=True)["reason"] == "private commit mismatch"
    with ExitStack() as stack:
        stack.enter_context(patch.object(sys, "argv", ["wire", "--payload", str(ROOT), "--seed", "5"]))
        original = stack.enter_context(patch.object(survival_actor.os, "execv", side_effect=SystemExit))
        try:
            survival_actor.main()
        except SystemExit:
            pass
        original.assert_called_once_with(sys.executable, [sys.executable, "-I", "-S", "-B", str(ROOT/"launch.py"), "--seed", "5"])


def audit():
    plan = read(PLAN)
    parents = ROOT / plan["parents"]
    assert sha(parents) == plan["parentsSha"]
    expected = {r["game"]: r for r in read(parents)}
    roster_pins = read(ROOT / plan["otherArchive"])["hashes"]
    out = ROOT / plan["output"]
    if out.is_dir() and any(out.iterdir()):
        raise FileExistsError(out)
    actor_type = survival_actor.with_survival_choice(Echo)
    groups = Counter()
    rows_checked = Counter()
    pins, events = {}, []
    discovery_sequences = set()
    checked_controls = False
    for group, directory, path, opponent in file_rows():
        groups[group] += 1
        replay_path = directory / "replay.json"
        for input_path in (replay_path, path):
            key = str(input_path.relative_to(ROOT))
            pins[key] = sha(input_path)
            if group == "separateRoster":
                assert pins[key] == roster_pins[key]
        replay = read(replay_path)
        game = replay["id"]
        frames = replay["frames"]
        sequence = hashlib.sha256(" ".join(f["move"] for f in frames[1:]).encode()).hexdigest()
        if group == "discovery":
            discovery_sequences.add(sequence)
        with path.open() as stream:
            rows = [json.loads(line) for line in stream]
        side = rows[0]["ply"] == 0
        seat = "white" if side else "black"
        actor = actor_type(side)
        first = None
        board = FowBoard()
        received_views = []
        lookup = {r["ply"]: r for r in rows}
        assert len(rows) == len(lookup)
        for ply, frame in enumerate(frames[:-1]):
            received_views.append(frame[seat])
            assert frame[seat] == observation(board, side)
            played = chess.Move.from_uci(frames[ply + 1]["move"])
            if board.turn == side:
                row = lookup.pop(ply)
                assert row["move"] == played.uci()
                expected_key = alternative(row)
                assert survival_actor.safer_candidate(row) == expected_key
                rows_checked[group] += 1
                actor.row = row
                move, record = actor.play(received_views, row["inputClockSeconds"], 2.)
                wrapper_seconds = time.perf_counter() - actor.returned_at
                received_views = []
                assert move in fow_moves(board) and actor.own == move
                if expected_key and first is None:
                    assert move.uci() == expected_key and record["survivalChoice"]["applied"]
                    assert actor.decision == (actor.enum.snapshot, expected_key) and record["move"] == expected_key
                    first = dict(group=group, game=game, side=seat, ply=ply, original=row["move"],
                                 alternative=expected_key, opponent=opponent,
                                 wrapperSeconds=wrapper_seconds,
                                 budgetSlackSeconds=row["budgetSeconds"] - row["decisionSeconds"],
                                 duplicateDiscovery=group != "discovery" and sequence in discovery_sequences,
                                 folder=str(directory.relative_to(ROOT)))
                    if not checked_controls:
                        controls(row, actor_type, [f[seat] for f in frames[:ply+1]], side)
                        checked_controls = True
                    # Check handoff on a separate controller. The archived stream
                    # continues only as shadow input to verify the one-use latch.
                    follow = actor_type(side)
                    follow.own = actor.own
                    check_following_observation(follow, board, move)
                else:
                    assert record == row and move == played
                actor.history.record_move(played)
            board.push(played)
        assert not lookup
        if first:
            events.append(first)
        if group == "discovery":
            sealed = expected.pop(game, None)
            assert bool(first) == bool(sealed)
            if sealed:
                assert sealed["traceSha"] == pins[str(path.relative_to(ROOT))]
                assert all(sealed[k] == first[k] for k in ("ply", "side", "original", "alternative"))
    assert not expected and checked_controls and groups == {"discovery": 148, "separateRoster": 72}
    save(out / "private-choices.json", events)
    save(out / "replay-pins.json", pins)
    by_opponent = defaultdict(Counter)
    examples = []
    for event in events:
        if event["group"] == "separateRoster" and not event["duplicateDiscovery"]:
            labels = first_step(ROOT/event["folder"], event)
            by_opponent[event["opponent"]][" to ".join(labels)] += 1
            examples.append(dict(game=event["game"], ply=event["ply"], moves=[event["original"], event["alternative"]], outcomes=labels))
    save(out / "separate-roster-first-step.json", examples)
    slack = [r["budgetSlackSeconds"] for r in events]
    overhead = sorted(r["wrapperSeconds"] for r in events)
    report = dict(games=groups, privateRows=rows_checked, choices=Counter(r["group"] for r in events),
                  firstStepByOpponent=by_opponent, minimumHistoricalSlack=min(slack), medianHistoricalSlack=statistics.median(slack),
                  localWrapperP95Milliseconds=1000*overhead[int(.95*(len(overhead)-1))],
                  historicalLowSlackChoices=sum(r["budgetSlackSeconds"] <= .010+r["wrapperSeconds"] for r in events),
                  duplicateDiscoveryChoices=sum(r["duplicateDiscovery"] for r in events),
                  sourcePins={str(p.relative_to(ROOT)): sha(p) for p in (Path(__file__), PLAN, Path(survival_actor.__file__),
                              ROOT/"benchmarks/private_openings/survival_parents.py", ROOT/"vendor/mit-starter/referee.py")},
                  artifactPins={name:sha(out/name) for name in ("private-choices.json", "replay-pins.json", "separate-roster-first-step.json")},
                  passed=True, nativeRuntimeVerified=False, strengthGames=0)
    save(out / "result.json", report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("sourcePins","artifactPins")}))


if __name__ == "__main__":
    with compute_slot("replay private two-action controller"):
        audit()
