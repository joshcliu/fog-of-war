"""Check which private histories a last-sighting representation can distinguish."""
from itertools import combinations
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_opponent_history.siblings import path_record, referee

INPUT = ROOT / "results/local-v6-opponent-history-siblings-2026-11-21.json"
OUTPUT = ROOT / "results/local-v6-opponent-memory-comparison-2026-11-21-v1.json"


def keys(events):
    views = [e for e in events if not e.startswith("move ")]
    own = tuple(e for e in events if e.startswith("move "))
    memory = [("?", -1)] * 64
    for ply, view in enumerate(views):
        assert len(view) == 64
        for square, cell in enumerate(view):
            if cell != "?":
                memory[square] = cell, ply
    return {"currentAndOwnMoves": (own, views[-1]),
            "lastSightAndOwnMoves": (own, views[-1], tuple(memory)),
            "full": tuple(events)}


def known_pairs():
    examples = []
    for case in json.loads(INPUT.read_bytes())["cases"]:
        observing_white = case["side"] == "black"
        for kind, paths in case["examples"].items():
            left, right = [keys(path_record(paths[name])[2][observing_white]) for name in ("path", "other")]
            equal = {k: left[k] == right[k] for k in left}
            assert equal["full"] == (kind == "wholeHistory")
            assert equal["currentAndOwnMoves"]
            assert not equal["full"] or equal["lastSightAndOwnMoves"]
            examples.append({"game": case["game"], "kind": kind, "same": equal})
    return examples


def transposition_witness():
    # Fixed legal opening prefixes and Black's fixed reply. Vary the order
    # of White's two moves. Stop at the first witness; this is an existence test.
    for prefix, black_reply in (([], "g8f6"), (["e2e4", "e7e5"], "b8c6"),
                                (["d2d4", "d7d5"], "g8f6"), (["c2c4", "e7e5"], "g8f6")):
        board = path_record(prefix)[0]
        starts = sorted(m.uci() for m in referee.fow_moves(board))
        for x, y in combinations(starts, 2):
            p, q = prefix + [x, black_reply, y], prefix + [y, black_reply, x]
            try:
                a, b = path_record(p), path_record(q)
            except referee.chess.IllegalMoveError:
                continue
            if not a or not b or a[0].fen(en_passant="fen") != b[0].fen(en_passant="fen"):
                continue
            ma, mb = keys(a[2][False]), keys(b[2][False])
            if ma["full"] == mb["full"] or ma["lastSightAndOwnMoves"] != mb["lastSightAndOwnMoves"]:
                continue
            sightings = [[e for e in state[2][False] if not e.startswith("move ")] for state in (a,b)]
            earlier = next(i for i, (u,v) in enumerate(zip(*sightings)) if u != v)
            cells = [{"square": referee.chess.square_name(i), "first": u, "second": v}
                     for i,(u,v) in enumerate(zip(sightings[0][earlier], sightings[1][earlier])) if u != v]
            return {"whiteMovesInOppositeOrder": [p,q], "opponent": "black", "sameFinalFen": a[0].fen(en_passant="fen"),
                    "firstDifferentPly": earlier, "differentSightings": cells}
    return None


if __name__ == "__main__":
    with compute_slot("Opposing private memory comparison on referee-certified paths"):
        examples = known_pairs()
        witness = transposition_witness()
        out = {"sourceSha256": hashlib.sha256(INPUT.read_bytes()).hexdigest(),
               "scriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "refereeSha256": hashlib.sha256(Path(referee.__file__).read_bytes()).hexdigest(),
               "examples": examples, "transpositionWitness": witness,
               "limits": "Selected short opening histories and a separate existence search. No frequency or playing-strength estimate."}
        with OUTPUT.open("x") as stream:
            json.dump(out, stream, indent=2)
            stream.write("\n")
        from collections import Counter
        print(Counter((r["kind"],r["same"]["lastSightAndOwnMoves"]) for r in examples), witness)

