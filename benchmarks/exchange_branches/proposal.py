"""Describe move-conditioned exchange continuations and represent their chance mass."""
from collections import Counter, defaultdict
from math import isclose
import chess
from referee import FowBoard
from benchmarks.king_support.proposal import quotas, systematic

VALUE = (0, 1, 3, 3, 5, 9, 0)


def captured(b, move):
    if b.is_en_passant(move):
        return 1
    return VALUE[b.piece_type_at(move.to_square) or 0] if b.is_capture(move) else 0


def promotion_gain(move):
    return VALUE[move.promotion] - 1 if move.promotion else 0


def exposed(b, side):
    square = b.king(side)
    return square is None or b.is_attacked_by(not side, square)


def line(b, move):
    side = b.turn
    gain = captured(b, move) + promotion_gain(move)
    b.push(move)
    try:
        if b.king(not side) is None:
            return 4, None
        if exposed(b, side):
            return 3, None
        best, reply = 0, None
        targets = b.occupied_co[side] & (b.rooks | b.queens)
        for take in list(b.generate_pseudo_legal_moves(to_mask=targets)):
            if not b.is_capture(take):
                continue
            loss = captured(b, take) + promotion_gain(take) - gain
            if loss <= 0:
                continue
            b.push(take)
            try:
                if exposed(b, not side):
                    continue
                repay = 0
                for ret in list(b.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[take.to_square])):
                    if not b.is_capture(ret):
                        continue
                    value = captured(b,ret) + promotion_gain(ret)
                    b.push(ret)
                    try:
                        if not exposed(b, side):
                            repay = max(repay,value)
                    finally:
                        b.pop()
                net = loss - repay
                name = take.uci()
                if net > best or (reply and net == best and name < reply):
                    best, reply = net, name
            finally:
                b.pop()
        return (2 if best >= 5 else int(best > 0)), reply
    finally:
        b.pop()


def profiles(fens, actions):
    moves = [chess.Move.from_uci(a) for a in actions]
    result = {}
    for fen in fens:
        board = FowBoard(fen)
        result[fen] = tuple(line(board, move) for move in moves)
    return result


def stratify(discovery, census, info, slots, exhaustive, rng):
    def label(fen):
        return tuple(item[0] for item in info[fen])
    groups = defaultdict(list)
    for fen in dict.fromkeys([*discovery,*census]):
        groups[label(fen)].append(fen)
    histogram = Counter(label(fen) for fen in census)
    keys = sorted(groups)
    assert len(keys) <= slots
    masses = [histogram[k] + int(not exhaustive) for k in keys]
    total = sum(masses)
    masses = [m/total for m in masses]
    caps = [len(groups[k]) for k in keys]
    counts = systematic(quotas(caps,masses,slots),slots,rng.random())
    selection = []
    for k,n,mass in zip(keys,counts,masses,strict=True):
        assert n>=1
        selection.extend((fen,mass*slots/n) for fen in rng.sample(groups[k],n))
    selection.sort()
    assert len(selection)==len(set(f for f,_ in selection))==slots
    assert isclose(sum(w for _,w in selection),slots)
    return selection, {str(k):dict(discovery=sum(label(f)==k for f in discovery),census=histogram[k],
                                  representatives=n,mass=m) for k,n,m in zip(keys,counts,masses)}
