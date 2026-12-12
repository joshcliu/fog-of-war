"""Development-only one-ply comparison on every traced turn of the fixed crisis archive."""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import time

from benchmarks.submission_composition.study import ROOT, read, save, sha

CASES = ROOT/"results/local-archived-emergency-choices-2026-11-15-v1/private.json"
CASE_SHA = "770da2c87e3eff094e3daa4218770e4f866ec3b47772fc565e5416c9cd2eca54"
SEED = 117631901


def replay(target):
    from benchmarks.emergency_standby.policy import prepare
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from referee import FowBoard, fow_moves, observation, outcome, position_key

    assert sha(CASES) == CASE_SHA
    cases = defaultdict(dict)
    for row in read(CASES):
        if row["route"] == "traced":
            group = cases[row["path"], row["side"]]
            assert row["ply"] not in group
            group[row["ply"]] = row
    decisions = []
    for (path, color), turns in cases.items():
        frames = read(ROOT/path)["frames"]
        history = PrivateHistory(color == "white")
        recent = deque(maxlen=12)
        for ply, frame in enumerate(frames[:-1]):
            history.accept(frame[color])
            if ply % 2 != int(color == "black"):
                continue
            played = frames[ply+1]["move"]
            if ply in turns:
                record = turns[ply]
                assert played == record["moves"][0]
                menu = history.legal_moves()
                begin = time.monotonic()
                move, report = prepare(history, menu, recent, SEED, begin + .020)
                seconds = time.monotonic() - begin
                decisions.append(dict(path=path, game=record["game"], group=record["group"], side=color,
                                      ply=ply, view=frame[color], menu=[m.uci() for m in menu],
                                      played=played, standby=move.uci(), seconds=seconds, policy=report))
            recent.append(played)
    assert len(decisions) == sum(map(len, cases.values()))
    # The policy choices above are frozen before loading hidden placements for audit.
    counts = defaultdict(Counter)
    for row in decisions:
        board = FowBoard()
        reps = Counter({position_key(board): 1})
        for frame in read(ROOT/row["path"])["frames"][1:row["ply"]+1]:
            board.push_uci(frame["move"])
            reps[position_key(board)] += 1
        assert observation(board, board.turn) == row["view"] and outcome(board, reps) is None
        menu = row.pop("menu")
        assert sorted(menu) == sorted(m.uci() for m in fow_moves(board))
        losing_result = "0-1" if board.turn else "1-0"
        fatal = set()
        for move in menu:
            board.push_uci(move)
            key = position_key(board)
            reps[key] += 1
            terminal = outcome(board, reps)
            if terminal and terminal[0] == losing_result:
                fatal.add(move)
            reps[key] -= 1
            board.pop()
        assert row["standby"] in menu and row["played"] == min(menu)
        row.update(fatalActions=sorted(fatal), legalCount=len(menu))
        count = counts[row["group"]]
        count["positions"] += 1
        count["alphabeticalImmediateLosses"] += row["played"] in fatal
        count["standbyImmediateLosses"] += row["standby"] in fatal
        count["uniformExpectedImmediateLosses"] += len(fatal)/len(menu)
        count["avoided"] += row["played"] in fatal and row["standby"] not in fatal
        count["introduced"] += row["standby"] in fatal and row["played"] not in fatal
    digest = hashlib.sha256(Path(__file__).with_name("policy.py").read_bytes()).hexdigest()
    payload = dict(cohortSha256=CASE_SHA, policySha256=digest, seed=SEED, games=len(cases),
                   groups=counts, maxPolicyMs=1000*max(r["seconds"] for r in decisions),
                   modes=Counter(r["policy"]["mode"] for r in decisions), rows=decisions)
    save(target, payload)
    print(json.dumps({k:v for k,v in payload.items() if k!="rows"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    replay(parser.parse_args().output)
