"""Compare a threat-directed nomination to two uniform controls on one private belief."""
from collections import defaultdict
import hashlib
import math
import random
from time import monotonic

import chess
from referee import FowBoard


def warning(row):
    guard = row.get("kingGuard") or {}
    count = guard.get("counts", {}).get(row["move"], (0, 0))
    return bool(row["source"] in ("search", "search_checkpoint") and guard.get("completed")
                and (guard["endpoint"], guard["digest"]) == (row["endpoint"], row["digest"])
                and count[0] == guard["worlds"] and count[1] > 0)


def risk_table(fens, actions, side):
    import fow_rust
    moves = [chess.Move.from_uci(action) for action in actions]
    encoded = [(m.from_square, m.to_square, m.promotion or 0) for m in moves]
    totals = {a: [0, 0] for a in actions}
    for start in range(0, len(fens), 64):
        counts = fow_rust.king_risk_counts(fens[start:start+64], encoded, side, .05)
        if counts is None:
            return None
        for a, (seen, danger) in zip(actions, counts, strict=True):
            totals[a][0] += seen
            totals[a][1] += danger
    return totals


def direction(fen, move, side):
    board = FowBoard(fen)
    board.push(move)
    king = board.king(side)
    if board.king(not side) is None:
        return ()
    if king is None:
        raise ValueError("Missing own king in a decision")
    kx, ky = chess.square_file(king), chess.square_rank(king)
    threats = set()
    for sq in board.attackers(not side, king):
        dx = chess.square_file(sq)-kx
        dy = chess.square_rank(sq)-ky
        kind = board.piece_type_at(sq)
        if kind != chess.KNIGHT:
            dx, dy = (dx > 0)-(dx < 0), (dy > 0)-(dy < 0)
        threats.add((kind, dx, dy))
    return tuple(sorted(threats))


def choose_samples(fens, original, side):
    # Proposal order was uniformly shuffled. Preserve it within each threat class.
    groups = defaultdict(list)
    move = chess.Move.from_uci(original)
    for i, fen in enumerate(fens):
        groups[direction(fen, move, side)].append(i)
    classes = sorted(groups)
    result = []
    for depth in range(max(map(len, groups.values()))):
        for key in classes:
            if depth < len(groups[key]):
                result.append(fens[groups[key][depth]])
                if len(result) == 64:
                    return result, len(classes)
    raise ValueError("Proposal too small")


def compare(ledger, row, side, seed):
    guard, native = row["kingGuard"], row["move"]
    size = ledger.size
    known = random.Random(0x4b494e47).sample(range(size), min(1000, size))
    assert len(known) == guard["worlds"]
    # Confirm the original risk table, including counts for unplayed alternatives.
    legal = sorted(guard["counts"])
    original_sample = ledger.native.get_by_index(known)
    archived = risk_table(original_sample, legal, side)
    if archived != guard["counts"]:
        return dict(status="different original guard" if archived else "audit scan timeout")
    values = {a: v for a, v in guard["values"].items() if math.isfinite(v)}
    maximum = max(values.values(), default=0.)
    actions = sorted({native} | {a for a,v in values.items() if maximum-v <= .2
                                   and guard["counts"].get(a,[0])[0] == len(known)})
    if len(actions) < 2:
        return dict(status="one comparable action")
    began = monotonic()
    rng = random.Random(hashlib.sha256(f"threat-clock-v1/{seed}/{row['digest']}".encode()).digest())
    excluded = set(known)
    available = [i for i in range(size) if i not in excluded]
    n_proposal = min(512, len(available)//2)
    n_validation = min(2048, len(available)-n_proposal)
    indices = rng.sample(available, n_proposal+n_validation)
    assert len(set(indices)) == len(indices) and not excluded.intersection(indices)
    fens = ledger.native.get_by_index(indices)
    proposal, validation = fens[:n_proposal], fens[n_proposal:]
    shared = monotonic()-began
    start = monotonic()
    validation_table = risk_table(validation, actions, side)
    shared += monotonic()-start
    if validation_table is None:
        return dict(status="validation timeout")
    results = {}
    for arm in ("uniform64", "directions64", "uniformAll"):
        start = monotonic()
        classes = None
        if arm == "directions64":
            sample, classes = choose_samples(proposal, native, side)
        else:
            sample = proposal[:64] if arm=="uniform64" else proposal
        proposal_table = risk_table(sample, actions, side)
        elapsed = shared+monotonic()-start
        selected = native
        nominee = None
        if proposal_table and elapsed <= 2:
            supported = [a for a in actions if proposal_table[a][0] == len(sample)
                         and validation_table[a][0] == len(validation)]
            if native in supported:
                nominee = min(supported, key=lambda a:(proposal_table[a][1], a!=native,
                                                       -values.get(a, -math.inf), a))
                if validation_table[native][1]-validation_table[nominee][1] >= 3:
                    selected = nominee
        results[arm] = dict(move=selected, nominee=nominee, seconds=elapsed, classes=classes,
                            completed=proposal_table is not None and elapsed<=2)
    return dict(status="measured", native=native, validationWorlds=n_validation,
                proposalWorlds=n_proposal, validation=validation_table, arms=results)
