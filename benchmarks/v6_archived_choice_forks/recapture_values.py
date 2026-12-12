"""Score both opening recaptures on the same 21 privately reconstructed boards."""
from contextlib import redirect_stdout
import gzip
import json
from pathlib import Path
import subprocess
import sys
from statistics import mean
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_archived_choice_forks.opening_review import chess, compatibles, referee
from benchmarks.v6_score_calibration.study import ENGINE, OUT, sha
from research.belief_runtime import PrivateInventory
from research.belief_runtime_raw import PlacementScorer
from research.resolve_prior import build_prior
from research.selfplay.private import PrivateStream


def learned_weights(views, own_moves, boards, model, color=chess.WHITE):
    stream = PrivateStream(color)
    scorer = PlacementScorer.load(model)
    captures = []
    for ply, view in enumerate(views):
        event = stream.observe(view)
        scorer.observe(event.features)
        if event.own_turn and ply + 1 < len(views):
            move = chess.Move.from_uci(own_moves[ply // 2])
            target = view[move.to_square]
            enemy = "pnbrqk" if color else "PNBRQK"
            captured = target.lower() if target in enemy else None
            if view[move.from_square].lower() == "p" and target == "-" and chess.square_file(move.from_square) != chess.square_file(move.to_square):
                captured = "p"
            if captured is not None:
                captures.append((captured, (chess.square_file(move.to_square) + chess.square_rank(move.to_square)) % 2))
            stream.record_move(move.uci())
    facts = PrivateInventory(color, len(views) - 1, 16 - len(captures), tuple(captures))
    squares = list(chess.SQUARES) if color else [s ^ 56 for s in chess.SQUARES]
    tokens = np.array([[b.piece_type_at(sq) if b.color_at(sq) == (not color) else 0
                        for sq in squares] for b in boards], dtype=np.uint8)
    scores = scorer.score(tokens, facts)
    keys = [t.tobytes() for t in tokens]
    endpoint = f"{color}-{len(views)}"
    prior = build_prior([b.fen(en_passant="fen", promoted=True) for b in boards], keys, dict(zip(keys, scores, strict=True)),
                        endpoint=endpoint, scored_endpoint=endpoint)
    return prior.alpha


def run(archive):
    with gzip.open(archive / "replay.json.gz", "rt") as stream:
        prefix = json.load(stream)["frames"][:13]
    views, own_moves = [f["white"] for f in prefix], [f["move"] for f in prefix[1::2]]
    boards = compatibles(views, own_moves)
    actions = ("d1d4", "f3d4")
    assert len(boards) == 21
    packets = [b.fen(en_passant="fen", promoted=True) + "\t" + a for b in boards for a in actions]
    extractor = OUT / "extract"
    proc = subprocess.run([extractor, ENGINE], input="\n".join(packets) + "\n", text=True,
                          capture_output=True, check=True)
    values = list(map(float, proc.stdout.splitlines()))
    assert len(values) == len(boards) * len(actions)
    rows = []
    for i, board in enumerate(boards):
        after = board.copy(stack=False)
        after.push_uci(actions[0])
        threats = [m.uci() for m in referee.fow_moves(after) if m.to_square == chess.D4]
        rows.append(dict(fen=board.fen(en_passant="fen", promoted=True), threats=threats,
                         utilities=dict(zip(actions, values[2*i:2*i+2], strict=True))))
    models = {}
    for seed in (2101132001, 2101132002):
        model = ROOT / "results/local-raw-root-scorer-2026-11-13-v1" / f"raw-{seed}.npz"
        weights = learned_weights(views, own_moves, boards, model)
        models[seed] = dict(sha256=sha(model), weights=weights,
                            knightRisk=sum(w for w, r in zip(weights, rows, strict=True) if "c6d4" in r["threats"]),
                            weightedMean={a: sum(w * r["utilities"][a] for w, r in zip(weights, rows, strict=True))
                                          for a in actions})
    return dict(stockfishSha256=sha(ENGINE), scorerSha256=sha(extractor), boards=rows, learned=models,
                unweightedMean={a: mean(r["utilities"][a] for r in rows) for a in actions},
                prefersQueen=sum(r["utilities"][actions[0]] > r["utilities"][actions[1]] for r in rows))


if __name__ == "__main__":
    with redirect_stdout(sys.stderr), compute_slot("archived-v6-opening-recapture-values"):
        result = run(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
