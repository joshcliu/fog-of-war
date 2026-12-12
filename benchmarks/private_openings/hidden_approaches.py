"""Matched private-root samples with a held-out, postgame attack label."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import random
from statistics import fmean
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/local-hidden-approach-sampling-2026-11-14-v1.json"


def stable(*values):
    return int.from_bytes(hashlib.sha256(repr(values).encode()).digest()[:8], "big")


def sequence(game):
    return hashlib.sha256(" ".join(f["move"] for f in game["frames"][1:]).encode()).hexdigest()


def can_take_king(board):
    square = board.king(not board.turn)
    return square is None or board.is_attacked_by(board.turn, square)


def mask_constraints(view):
    empty = sum(chess.BB_SQUARES[i] for i, c in enumerate(view) if c == "-")
    pieces = [(i, chess.Piece.from_symbol(c)) for i, c in enumerate(view) if c not in "?-"]
    return empty, pieces


def expand(roots, side, known_own, views):
    """Only hypotheses, our already played move, and three private observations."""
    empty, pieces = mask_constraints(views[2])
    pool = {}
    for fen in dict.fromkeys(roots):
        board = FowBoard(fen)
        if board.turn != side or observation(board, side) != views[0] or known_own not in fow_moves(board):
            continue
        board.push(known_own)
        if can_take_king(board) or observation(board, side) != views[1]:
            continue
        for reply in fow_moves(board):
            board.push(reply)
            if not (empty & board.occupied) and not can_take_king(board):
                if all(board.piece_at(i) == piece for i, piece in pieces) and observation(board, side) == views[2]:
                    key = position_key(board)
                    if key not in pool:
                        pool[key] = board.copy(stack=False)
            board.pop()
    return list(pool.values())


def signature(board, hidden, side):
    king = board.king(side)
    opp = board.occupied_co[not side]
    occupied = board.occupied
    for kind in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        origins = int(board.pieces_mask(kind, not side)) & hidden
        for origin in chess.scan_forward(origins):
            # The slider vacates its origin before looking along the ray from the king.
            remaining = occupied ^ chess.BB_SQUARES[origin]
            destinations = chess.BB_KNIGHT_ATTACKS[king] if kind == chess.KNIGHT else 0
            if kind in (chess.QUEEN, chess.ROOK):
                destinations |= chess.BB_RANK_ATTACKS[king][chess.BB_RANK_MASKS[king] & remaining]
                destinations |= chess.BB_FILE_ATTACKS[king][chess.BB_FILE_MASKS[king] & remaining]
            if kind in (chess.QUEEN, chess.BISHOP):
                destinations |= chess.BB_DIAG_ATTACKS[king][chess.BB_DIAG_MASKS[king] & remaining]
            targets = board.attacks_mask(origin) & destinations & ~opp
            if targets:
                target = chess.lsb(targets)
                dx = chess.square_file(target) - chess.square_file(king)
                dy = chess.square_rank(target) - chess.square_rank(king)
                return (kind, int(chess.square_file(origin) >= 4), int(chess.square_rank(origin) >= 4),
                        (dx > 0) - (dx < 0), (dy > 0) - (dy < 0))
    return ()


def stratified(order, labels, rng):
    groups = defaultdict(list)
    for i in order[24:]:
        groups[labels[i]].append(i)
    rare = sorted((g for g in groups if g), key=lambda g: (len(groups[g]), g))[:7]
    strata = [groups[g] for g in rare]
    other = [i for g, members in groups.items() if g not in rare for i in members]
    if other:
        strata.append(other)
    slots = [1] * len(strata)
    while sum(slots) < 8:
        j = max((i for i,s in enumerate(strata) if slots[i] < len(s)), key=lambda i: len(strata[i]) / (1+slots[i]))
        slots[j] += 1
    n = len(order)
    weights = {i: 1/n for i in order[:24]}
    for members, count in zip(strata, slots):
        for i in rng.sample(members, count):
            weights[i] = len(members) / (n * count)
    assert len(weights) == 32 and abs(sum(weights.values())-1) < 1e-9
    return weights


def threat_after(board, side, own, reply):
    if own not in fow_moves(board):
        return False
    board = board.copy(stack=False)
    board.push(own)
    if can_take_king(board) or reply not in fow_moves(board):
        return False
    board.push(reply)
    return not can_take_king(board) and board.is_attacked_by(not side, board.king(side))


def score_game(folder):
    plan = read(PLAN)
    replay = read(folder / "replay.json")
    rows = [json.loads(l) for l in (folder / "parent.jsonl").open()]
    seat = "white" if rows[0]["ply"] % 2 == 0 else "black"
    side = seat == "white"
    assert replay[seat].startswith("Frozen combined parent")
    frames = replay["frames"]
    by_ply = {r["ply"]: r for r in rows}
    results, flow = [], Counter()
    real = FowBoard()
    for ply in range(len(frames)-1):
        if ply > 1 and ply in by_ply and ply+3 < len(frames):
            prev = by_ply[ply-2]
            past_own = chess.Move.from_uci(prev["move"])
            assert past_own.uci() == frames[ply-1]["move"] and observation(real,side) == frames[ply][seat]
            flow["decision"] += 1
            pool = expand(prev["roots"], side, past_own, [f[seat] for f in frames[ply-2:ply+1]])
            flow["nonempty"] += bool(pool)
            if len(pool) > 32:
                original = len(pool)
                rng = random.Random(stable(plan["seed"], folder.name, ply))
                if len(pool) > 256:
                    pool = rng.sample(pool, 256)
                hidden = sum(chess.BB_SQUARES[i] for i, c in enumerate(frames[ply][seat]) if c == "?")
                start = perf_counter()
                labels = [signature(b, hidden, side) for b in pool]
                label_ms = (perf_counter()-start)*1000
                draws, times = [], []
                for repeat in range(8):
                    order = list(range(len(pool)))
                    rng.shuffle(order)
                    start = perf_counter()
                    weights = stratified(order, labels, rng)
                    times.append(label_ms + (perf_counter()-start)*1000)
                    draws.append((order[:32], weights))
                # The validator first receives the played moves and true board here.
                own = chess.Move.from_uci(frames[ply+1]["move"])
                reply = chess.Move.from_uci(frames[ply+2]["move"])
                seen = [threat_after(b, side, own, reply) for b in pool]
                is_attack = threat_after(real, side, own, reply)
                arms = [[int(any(seen[i] for i in pair[j])) for pair in draws] for j in (0,1)]
                results.append(dict(ply=ply, realAttack=is_attack, proposals=original, used=len(pool),
                                    threats=sum(seen), own=own.uci(), reply=reply.uci(), uniformHits=sum(arms[0]),
                                    stratifiedHits=sum(arms[1]), selectorMs=times))
        real.push(chess.Move.from_uci(frames[ply+1]["move"]))
    return dict(game=folder.name, seat=seat, trajectory=sequence(replay), replaySha=sha(folder/"replay.json"),
                traceSha=sha(folder/"parent.jsonl"), flow=flow, turns=results)


def percentile(values, q):
    return sorted(values)[int((len(values)-1)*q)]


def main():
    plan = read(PLAN)
    output = ROOT / plan["output"]
    output.mkdir(exist_ok=False)
    folders = sorted((ROOT / plan["archive"]).glob("screen-*-*"))
    assert len(folders) == plan["games"]
    development = read(ROOT/"benchmarks/plans/local-submission-material-history-2026-11-13-v1.json")
    earlier = {sequence(read(ROOT / p / "replay.json")) for p in development["gameFolders"]}
    sequences = [sequence(read(f/"replay.json")) for f in folders]
    assert earlier.isdisjoint(sequences)
    with ProcessPoolExecutor(max_workers=plan["workers"]) as workers:
        games = list(workers.map(score_game, folders))
    save(output/"games.json", games)
    counts = Counter()
    events = [r for g in games for r in g["turns"]]
    for g in games:
        counts.update(g["flow"])
    cohorts, bootstrap = {}, []
    for target, name in [(True, "attack"), (False, "quiet")]:
        cells = [r for r in events if r["realAttack"]==target]
        cohorts[name] = dict(decisions=len(cells), games=sum(any(r["realAttack"]==target for r in g["turns"]) for g in games),
            represented=sum(bool(r["threats"]) for r in cells),
            uniformHitRate=fmean(r["uniformHits"]/8 for r in cells) if cells else None,
            strataHitRate=fmean(r["stratifiedHits"]/8 for r in cells) if cells else None)
    # Exact duplicate full games (if any) share one bootstrap cluster.
    clusters = defaultdict(list)
    for g in games:
        clusters[g["trajectory"]].extend(r for r in g["turns"] if r["realAttack"])
    rng = random.Random(plan["seed"])
    population = list(clusters.values())
    for _ in range(2000):
        sample=[r for group in rng.choices(population,k=len(population)) for r in group]
        if sample:
            bootstrap.append(fmean((r["stratifiedHits"]-r["uniformHits"])/8 for r in sample))
    a,q = cohorts["attack"], cohorts["quiet"]
    interval = [percentile(bootstrap,p) for p in (.025,.975)] if bootstrap else [None,None]
    p95 = percentile([t for r in events for t in r["selectorMs"]],.95) if events else None
    passed = bool(a["decisions"] >= 20 and a["games"] >= 8 and a["strataHitRate"]-a["uniformHitRate"] >= .05
                and interval[0] > 0 and q["decisions"] and q["strataHitRate"]-q["uniformHitRate"] <= .02 and p95 <= 50)
    result = dict(games=len(games), distinctTrajectories=len(clusters), flow=counts, eligible=len(events),
                  cohorts=cohorts, differenceGameCI=interval, selectorP95ms=p95, passed=passed,
                  protocolSha=sha(PLAN), sourceSha=sha(Path(__file__)), rowsSha=sha(output/"games.json"))
    save(output/"result.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("held-out hidden-approach sampling on private search histories"):
        main()
