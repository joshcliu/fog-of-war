"""Conditional risk on one world, using a defender's observations up to this turn."""
from math import log1p
import chess

GEOMETRY = ("ply", "material", "pieces", "legal", "check", "checkers", "unsafe", "safeKing",
            "unsafeKing", "unsafeCapture", "unsafeValuableCapture", "longRange", "edge")
CURRENT = ("view", "visibleCheck", "hiddenUnsafe", "hiddenKing", "hiddenCapture", "hiddenValuable",
           "hiddenNonKingQuiet")
HISTORY = ("forgottenUnsafe", "forgottenKing", "forgottenCapture", "forgottenCheck", "viewChange",
           "newEnemies", "lostEnemies")
VALUE = (0, 1, 3, 3, 5, 9, 0)


def features(board, history, ply):
    defender = board.turn
    enemy = not defender
    king = board.king(defender)
    checks = list(board.attackers(enemy, king))
    view = history[-1]
    memory = history[-7:-1]
    older = memory[-1] if memory else view
    known = {sq for sq in chess.scan_forward(board.occupied_co[enemy]) if view[sq] != "?"}
    remembered = {sq for sq in chess.scan_forward(board.occupied_co[enemy])
                  if any(past[sq] == board.piece_at(sq).symbol() for past in memory)}
    material = sum(VALUE[t] * (len(board.pieces(t, defender)) - len(board.pieces(t, enemy)))
                   for t in range(1, 6))
    moves = list(board.generate_pseudo_legal_moves())
    bad = set()
    count = dict.fromkeys(GEOMETRY + CURRENT + HISTORY, 0.)
    king_moves = 0
    for move in moves:
        king_move = move.from_square == king
        king_moves += king_move
        capture = board.is_capture(move)
        valuable = VALUE[board.piece_type_at(move.to_square) or 0] >= 3
        board.push(move)
        # No enemy piece moved in this step. Its source square in the
        # post-move attack map can be compared to the defender's memory.
        attack_mask = board.attackers_mask(enemy, board.king(defender))
        board.pop()
        if not attack_mask:
            continue
        sources = chess.SquareSet(attack_mask)
        bad.add(move)
        count["unsafeKing"] += king_move
        count["unsafeCapture"] += capture
        count["unsafeValuableCapture"] += capture and valuable
        count["longRange"] += any(board.piece_type_at(sq) in (chess.ROOK, chess.BISHOP, chess.QUEEN)
                                  for sq in sources)
        if known.isdisjoint(sources):
            count["hiddenUnsafe"] += 1
            count["hiddenKing"] += king_move
            count["hiddenCapture"] += capture
            count["hiddenValuable"] += capture and valuable
            count["hiddenNonKingQuiet"] += not (capture or king_move)
            if remembered.isdisjoint(sources):
                count["forgottenUnsafe"] += 1
                count["forgottenKing"] += king_move
                count["forgottenCapture"] += capture
    total = len(moves)
    if not bad or len(bad) == total:
        return None, bad, total
    for field in count:
        count[field] /= total
    enemy_symbols = "pnbrqk" if defender else "PNBRQK"
    count.update(ply=ply/100., material=material/10., pieces=chess.popcount(board.occupied)/32.,
                 legal=log1p(total), check=float(bool(checks)), checkers=len(checks),
                 unsafe=len(bad)/total, safeKing=king_moves/total-count["unsafeKing"],
                 edge=float(chess.square_rank(king) in (0, 7) or chess.square_file(king) in (0, 7)),
                 view=1-view.count("?")/64., visibleCheck=float(bool(known.intersection(checks))),
                 forgottenCheck=float(bool(checks) and (known | remembered).isdisjoint(checks)),
                 viewChange=sum(a != b for a, b in zip(older, view))/64.,
                 newEnemies=sum(b in enemy_symbols and a != b for a, b in zip(older, view))/8.,
                 lostEnemies=sum(a in enemy_symbols and a != b for a, b in zip(older, view))/8.)
    return count, bad, total
