"""Reconstruct case 333 worlds from a common legal prefix before either intervention."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys


ARENA = Path("/mnt/md0/jcliu/fow-arena-route")
SOURCE = ARENA / "runs/rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19/games/stock-333-white.json.gz"
ROOTS = ARENA / "runs/rc18-quiet-frontier-20261202-v1/private-two-case-highwork-v1/333-candidate/roots.tsv"
PREFIX_PLIES = 79
TARGET_PLY = 82


def hash_bytes(value):
    return hashlib.sha256(value).hexdigest()


def checked(path, expected):
    blob = path.read_bytes()
    if hash_bytes(blob) != expected:
        raise ValueError(f"Changed input: {path}")
    return blob


def main():
    sys.path.insert(0, str(ARENA / "src"))
    import referee as ref
    import chess

    replay = checked(SOURCE, "05808c11c35e3316c169d12c52802d38ead565ae584fe4be11b90df15d752429")
    roots = checked(ROOTS, "8ebaa12994a118dade27b4b9746e7274f13b9aed60069094fdbeb6d035ae58c5")
    frames = json.loads(gzip.decompress(replay))["frames"][:TARGET_PLY + 1]
    target = {}
    for line in roots.decode().splitlines():
        if line.startswith("root\t"):
            _, idx, prior, reach, fen = line.split("\t")
            if fen in target:
                raise ValueError("Repeated target board")
            target[fen] = dict(rootId=int(idx), prior=float(prior), reach=float(reach))
    if len(target) != 14:
        raise ValueError("Unexpected target roster")

    board = ref.FowBoard()
    positions = Counter({ref.position_key(board): 1})
    prefix = []
    black_views = []
    for i, frame in enumerate(frames[:PREFIX_PLIES + 1]):
        if i:
            move = board.parse_uci(frame["move"])
            board.push(move)
            prefix.append(move.uci())
            positions[ref.position_key(board)] += 1
        black_view = ref.observation(board, chess.BLACK)
        if (ref.outcome(board, positions) or black_view != frame["black"] or
                ref.observation(board, chess.WHITE) != frame["white"]):
            raise ValueError(f"Invalid shared prefix at ply {i}")
        black_views.append(black_view)

    options = defaultdict(list)
    def extend(next_ply, moves, views):
        if next_ply > TARGET_PLY:
            fen = board.fen(en_passant="fen", promoted=True)
            options[fen].append((moves, views))
            return
        white = board.turn == chess.WHITE
        legal = [board.parse_uci(frames[next_ply]["move"])] if white else sorted(ref.fow_moves(board), key=lambda m: m.uci())
        for move in legal:
            board.push(move)
            key = ref.position_key(board)
            positions[key] += 1
            if not ref.outcome(board, positions) and ref.observation(board, chess.WHITE) == frames[next_ply]["white"]:
                extend(next_ply + 1, moves + [move.uci()], views + [ref.observation(board, chess.BLACK)])
            positions[key] -= 1
            board.pop()

    extend(PREFIX_PLIES + 1, [], [])
    missing = set(target) - set(options)
    if missing:
        raise ValueError(f"Missing legal witness for {sorted(missing)}")
    rows = []
    for fen, data in target.items():
        paths = sorted(options[fen])
        tail, views = paths[0]
        rows.append(dict(**data, fen=fen, moves=prefix + tail, suffix=tail,
                         compatibleSuffixes=len(paths), suffixes=[p[0] for p in paths],
                         blackViewsSHA256=hash_bytes("\n".join(black_views + views).encode())))
    return dict(replaySHA256=hash_bytes(replay), rootsSHA256=hash_bytes(roots),
                refereeSHA256=hash_bytes(Path(ref.__file__).read_bytes()),
                commonActualPlies=PREFIX_PLIES, targetPly=TARGET_PLY,
                whiteViewsSHA256=hash_bytes("\n".join(f["white"] for f in frames).encode()),
                rule="All legal nonterminal histories on plies 80–82 with the original White moves and views, conditional on the actual first 79 plies. Lexical suffix if tied.",
                extraEndpoints=sorted(set(options) - set(target)), boards=rows)


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
