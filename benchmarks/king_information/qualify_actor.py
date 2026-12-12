"""Exercise the packaged move commit and an unmodified cold search from a private history."""
import copy
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def qualify(payload, request):
    sys.path[:0] = [str(payload/"correctness/native"), str(payload/"correctness/source/src"),
                    str(payload/"runtime/site-packages"), str(payload), str(payload/"vendor/mit-starter")]
    import chess
    from benchmarks.misty_catastrophe_shortcircuit import policy
    from benchmarks.misty_resolve_throughout.configuration import configure
    import king_information_controller as integration
    import king_information_policy as information

    configure(payload/"runtime/stockfish", enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1", FOW_EQ_CF_REACH="1")
    parent = policy.Controller
    integration.install()
    c = policy.Controller(request["side"] == "white", request["seed"], catastrophe_shortcircuit=True)
    try:
        end = time.monotonic() + 125.
        for ply, view in enumerate(request["observations"]):
            own = request["ownMoves"].get(str(ply-1))
            if own:
                c.own = chess.Move.from_uci(own)
            c.accept([view])
            c.enum.advance(end)
            assert c.enum.native.finished() and time.monotonic() < end
        snap = c.enum.snapshot
        native = request["row"]
        assert (snap.endpoint, snap.digest) == (native["endpoint"], native["digest"])
        pair = information.native_pair(native)
        assert list(pair) == request["actions"]
        clock = request["clock"]

        def archived_search(controller, *args):
            controller.own = chess.Move.from_uci(pair[0])
            controller.decision = (snap, pair[0])
            return controller.own, copy.deepcopy(native)

        with patch.object(parent, "play", archived_search):
            move, row = c.play([], clock, 2.)
            assert row["kingInformation"]["applied"] and move.uci() == pair[1]
            assert c.own == move and c.decision == (snap, move.uci()) and c.information_used
            receipt = row["kingInformation"]
            next_move, next_row = c.play([], clock, 2.)
            assert next_move.uci() == pair[0] and "kingInformation" not in next_row
            c.information_used = False
            # Monotonic clock crosses the cap before the comparison starts.
            now = time.monotonic()
            with patch.object(integration, "monotonic", side_effect=[now-10., now, now]):
                move, expired = c.play([], clock, 2.)
            assert expired["kingInformation"]["measurement"] is None and not c.information_used
            assert c.own == move and c.decision == (snap, pair[0])
        move, row = c.play([], clock, 2.)
        assert move in c.history.legal_moves() and c.own == move
        assert row["source"] == "search" and row["error"] is None and row["iterations"] > 0
        assert c.decision == (snap, move.uci()) and row["decisionSeconds"] < row["budgetSeconds"] + .35
        return dict(archivedCommit=receipt, deadlinePreserved=True, onceOnly=True,
                    freshSearch={k:row.get(k) for k in ("ply","source","move","kingInformation",
                                                         "iterations","budgetSeconds","decisionSeconds")})
    finally:
        c.close()


if __name__ == "__main__":
    payload, case, result = map(Path, sys.argv[1:])
    data = qualify(payload, json.loads(case.read_text()))
    with result.open("x") as handle:
        json.dump(data, handle, indent=2, allow_nan=False)
