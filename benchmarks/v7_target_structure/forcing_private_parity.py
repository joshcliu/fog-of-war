"""Cross-check the older 34.Nf6 fixture with two independent fog enumerators."""
import hashlib
import json
import os
from pathlib import Path
import sys

from benchmarks.v7_target_structure import forcing_private_case as fixture

ROOT = fixture.ROOT
RUST = ROOT / ".build/misty-macos-private-castling-v1/native"
PLAN = fixture.PLAN.with_name("local-v7-forcing-private-parity-2026-11-27-v1.json")
REPORT = fixture.REPORT.with_name(fixture.REPORT.stem + "-parity.json")
SEALED = fixture.REPORT.with_name(fixture.REPORT.stem + "-decisions.json")
FAILURE = fixture.REPORT.with_name(fixture.REPORT.stem + "-failure.json")
CHESS = fixture.ref.chess


def private_masks(sight):
    def mask(symbol):
        return sum(1 << sq for sq, piece in enumerate(sight) if piece == symbol)

    visible = sum(1 << sq for sq, piece in enumerate(sight) if piece != "?")
    return [visible, *(mask(symbol) for symbol in "PNBRQKpnbrqk")]


def canonical(board):
    return board.fen(en_passant="xfen", promoted=True)


def fen_digest(fens):
    return hashlib.sha256("\n".join(sorted(fens)).encode()).hexdigest()


def run():
    plan = fixture.read(PLAN)
    assert all(fixture.digest(ROOT / path) == sha for path, sha in plan["pins"].items())
    os.environ["RAYON_NUM_THREADS"] = "1"
    sys.path.insert(0, str(RUST))
    import fow_rust

    case = fixture.read(fixture.PLAN)["fixture"]
    path = ROOT / case["file"]
    frames = fixture.read(path)["frames"]
    n = case["ply"] // 2 + 1
    private = [(move, sights) for _, move, sights, _ in fixture.history.private_turns(frames, "white", n)]
    state = fow_rust.PEnumState([CHESS.STARTING_FEN])
    sizes = []
    for move, sights in private:
        if move != "-":
            action = CHESS.Move.from_uci(move)
            after_own, after_opp = sights
            state.update_own_move_obs(True, action.from_square, action.to_square, action.promotion or 0,
                                      *private_masks(after_own))
            lost = [sq for sq, piece in enumerate(after_own) if piece.isupper() and not after_opp[sq].isupper()]
            assert len(lost) <= 1
            state.update_opp_move(False, True, *private_masks(after_opp), lost[0] if lost else -1, -1)
        sizes.append(state.size())
    independent = {canonical(fixture.ref.FowBoard(fen)) for fen in state.all_positions()}
    with fixture.history.closing(fixture.history.NativeBelief(True, capacity=20000)) as native:
        normalized = []
        for move, views in private:
            if move != "-":
                native.record_move(CHESS.Move.from_uci(move))
            for view in views:
                native.observe(view)
            normalized.append(len({canonical(b) for b in native.positions.values()}))
        boards = list(native.positions.values())
    original = fixture.read(SEALED)
    assert fen_digest(b.fen(en_passant="fen", promoted=True) for b in boards) == original["sha256"]
    endpoint = {canonical(b) for b in boards}
    logged = [json.loads(line) for line in path.with_name("candidate.jsonl").read_text().splitlines()][:n]
    actual = fixture.ref.FowBoard()
    for frame in frames[1:case["ply"] + 1]:
        actual.push_uci(frame["move"])
    report = dict(protocol=fixture.digest(PLAN), endpointSha256=fen_digest(independent),
                  sizes=sizes, rustReproducesLoggedCounts=sizes == [row["currentWorlds"] for row in logged],
                  untruncated=all(not row["truncated"] for row in logged), normalizedReferenceSizes=normalized,
                  normalizedReferenceMatchesRust=normalized == sizes, identicalEndpoint=endpoint == independent,
                  distinctEndpointSizes=[len(endpoint), len(independent)], trueEndpointIncluded=canonical(actual) in independent,
                  originalDecisions=fixture.digest(SEALED))
    fixture.write(REPORT, report)
    print(report)
    return all(report[k] for k in ("rustReproducesLoggedCounts", "untruncated",
                                   "normalizedReferenceMatchesRust", "identicalEndpoint", "trueEndpointIncluded"))


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        library, = RUST.glob("fow_rust/*.so")
        inputs = [Path(__file__), library, fixture.PLAN, SEALED, FAILURE, fixture.history.LIBRARY,
                  Path(fixture.ref.__file__)]
        fixture.write(PLAN, dict(pins={str(p.relative_to(ROOT)): fixture.digest(p) for p in inputs},
            method="Cross-check the already sealed decision against an independently implemented Rust exact updater using only White inputs, an initial standard board, and no sampling. Compare every Rust size with the original older Linux log. At every turn deduplicate the reference by FOW pseudo-legal EP, preserving halfmove and fullmove counters, and compare counts. Require equality of complete canonical endpoint sets, plus inclusion of the actual board after private processing. This does not recreate Linux sampled search roots or probability weights."))
    elif not sys.argv[1:]:
        raise SystemExit(0 if run() else 1)
    else:
        raise SystemExit("use register or no arguments")
