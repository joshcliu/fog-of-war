"""Replay the sealed two-ply selector with the course referee's terminal rules."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice import learned_choice
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player


def referee_points(board, focal):
    # A saved search root has no previous position counts. Both versions here
    # omit pre-root repetition; actual terminal matches use the full history.
    result = outcome(board, Counter())
    if result is None:
        return None
    return {"1-0": float(focal), "0-1": float(not focal), "1/2-1/2": 0.5}[result[0]]


def review():
    design = ROOT/"benchmarks/exchange_choice/learned_choice_design.json"
    protocol = read(design)
    plan = read(ROOT/protocol["branchProtocol"])
    directory = ROOT/"results"/protocol["id"]
    choices = read(directory/"choices.json")
    assert choices["runnerSha256"] == sha(Path(learned_choice.__file__))
    assert choices["modelSha256"] == sha(ROOT/protocol["model"])
    assert choices["designSha256"] == sha(design)
    model = Player(ROOT/protocol["model"])
    original = learned_choice.terminal
    # Synthetic move-generator fixture. Both kings are present, the pawn rank
    # blocks the bishops, and every forward pawn square is occupied.
    closed = FowBoard("KBBBBBBB/PPPPPPPP/8/8/8/8/8/4k3 w - - 0 1")
    for board in (closed, closed.mirror()):
        assert not fow_moves(board) and outcome(board, Counter())[1] == "No legal moves"
        assert original(board, board.turn) == .5 and referee_points(board, board.turn) == 0
        assert referee_points(board, not board.turn) == 1
    counts = Counter()
    def checked(board, focal):
        before, after = original(board, focal), referee_points(board, focal)
        counts["evaluated"] += 1
        counts["originalDisagreements"] += before != after
        if after is not None:
            counts["terminalEvaluations"] += 1
        return after
    comparisons = []
    for saved in choices["cases"]:
        case = plan["cases"][str(saved["index"])]
        trace = ROOT/case["sourceFolder"]/"opponent.jsonl"
        assert sha(trace) == plan["remoteHashes"][str(trace.relative_to(ROOT))]
        row = next(r for r in map(json.loads, trace.read_text().splitlines()) if r["ply"] == case["ply"])
        offset = random.Random(protocol["seed"] + saved["index"]).random()
        quantiles = [(i + offset)/protocol["samples"] for i in range(protocol["samples"])]
        with patch.object(learned_choice, "terminal", checked):
            values = learned_choice.estimate(row["roots"], case["actions"], case["ply"], quantiles, model)
        comparisons.append(dict(index=saved["index"], maxScoreChange=max(abs(a-b) for a,b in
                                zip(values, saved["values"], strict=True)),
                                changedChoice=int(values[1]-values[0] > protocol["threshold"]) != saved["selected"]))
    report = dict(counts=dict(counts), comparisons=comparisons, largestScoreChange=max(r["maxScoreChange"] for r in comparisons),
                  changedChoices=sum(r["changedChoice"] for r in comparisons), choicesSha256=sha(directory/"choices.json"),
                  refereeSha256=sha(ROOT/"vendor/mit-starter/referee.py"), auditSha256=sha(Path(__file__)))
    path = directory/"terminal-rules-audit.json"
    if path.exists():
        assert read(path) == report
    else:
        save(path, report)
    print({k:v for k,v in report.items() if k != "comparisons"})


if __name__ == "__main__":
    with compute_slot("check terminal semantics of every frozen learned exchange decision"):
        review()
