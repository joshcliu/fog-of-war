"""Retrospective calibration of simulated private policies using the original 32 played continuations."""
from collections import Counter
import json
from pathlib import Path
import sys
import ctypes as C

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.private_context import encode
from benchmarks.submission_composition.study import read, save, sha
from research.private_exchange_forecast import PrivateExchangeForecast, Line

PROTOCOL = Path(__file__).with_name("private_exchange_protocol.json")


def king_capturable(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def assess():
    protocol = read(PROTOCOL)
    plan = read(ROOT/protocol["originsPlan"])
    out = ROOT/protocol["output"]
    seal = read(out/"seal.json")
    assert seal["predictions"] == sha(out/"choices.json")
    choices = {r["origin"]: r for r in read(out/"choices.json")}
    params = read(ROOT/protocol["responseModel"])
    modeled = PrivateExchangeForecast(out/"private_exchange.so", ROOT/params["lookup"], ROOT/params["head"])
    rows = []
    for case in plan["cases"].values():
        game = read(ROOT/case["sourceFolder"]/"replay.json")
        board = FowBoard()
        frames = game["frames"]
        for frame in frames[1:case["ply"]+1]:
            board.push_uci(frame["move"])
        history = read(ROOT/plan["discovery"]/case["id"]/(case["side"]+"-private.json"))
        private_view = history["observations"][-1]
        assert observation(board, board.turn) == private_view
        assert frames[case["ply"]+1]["move"] == case["native"]
        values = (C.c_double*224)(*modeled.quantiles(history))
        lines = (Line*32)()
        assert modeled.simulate(board.fen(en_passant="fen").encode(), private_view.encode(), case["native"].encode(),
                                32, values, modeled.model.logits, modeled.model.weights, lines) == 32
        prefix_end = len(frames)-1-case["ply"]
        focal = choices[case["id"]]
        assert focal["abstention"] is None
        actual = float(prefix_end <= 8)
        rows.append(dict(origin=case["id"], actualTerminal=actual, remainingPlies=prefix_end,
                         sampledTerminal=focal["estimates"][0]["terminalFraction"],
                         physicalBoardTerminal=sum(x.terminal for x in lines)/32, nextMoves=[]))
        board.push_uci(case["native"])
        for frame in frames[case["ply"]+2:case["ply"]+9]:
            seen = observation(board, board.turn)
            assert seen == frames[frame["ply"]-1]["white" if board.turn else "black"]
            options = list(fow_moves(board))
            keys, features = encode(seen, board.turn, options)
            z = np.asarray(modeled.model.logits)[keys] + np.asarray(modeled.model.weights)[features].sum(axis=1)
            probabilities = np.exp(z-z.max())
            probabilities = .95*probabilities/probabilities.sum()+.05/len(options)
            chosen = board.parse_uci(frame["move"])
            observed_loss = None
            risk = 0.
            for move, probability in zip(options, probabilities, strict=True):
                board.push(move)
                lost = king_capturable(board)
                risk += probability*lost
                if move == chosen:
                    observed_loss = int(lost)
                board.pop()
            assert observed_loss is not None
            rows[-1]["nextMoves"].append(dict(ply=frame["ply"], move=chosen.uci(), observed=observed_loss, predicted=risk))
            board.push(chosen)
    actions = [a for row in rows for a in row["nextMoves"]]
    summary = dict(cases=len(rows), actualTerminal=sum(r["actualTerminal"] for r in rows),
                   expectedFromPrivateSample=sum(r["sampledTerminal"] for r in rows),
                   expectedWithPhysicalBoard=sum(r["physicalBoardTerminal"] for r in rows),
                   nextActions=len(actions), actualKingExposure=sum(a["observed"] for a in actions),
                   modeledKingExposure=sum(a["predicted"] for a in actions),
                   note="Retrospective original games. The physical board is used only to diagnose a frozen model after choices are sealed. Each terminal expectation integrates the fixed simulated policy. The next-action exposure calculation uses the true board to label actions only after their probabilities are computed from the acting player's observation.")
    report = dict(summary=summary, rows=rows, inputs=seal["predictions"], implementation=sha(__file__))
    dest = out/"source-replay-calibration.json"
    if dest.exists():
        assert read(dest) == report
    else:
        save(dest, report)
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("check rollout hazard calibration in actual held-aside middlegames"):
        assess()
