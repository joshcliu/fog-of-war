"""Choose once from the moving seat's reconstructed, private v7 search."""
import math
import chess
import referee

VALUE = (0, 1, 3, 3, 5, 9, 0)
EPS = 1e-10


def gain(board, move):
    victim = board.piece_type_at(move.to_square) or 0
    return VALUE[victim] + int(board.is_en_passant(move)) + (VALUE[move.promotion]-1 if move.promotion else 0)


def king_exposed(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def reply_gain(board, target=None, remaining=3):
    """Best optional capture, followed by alternating legal captures on that square."""
    best = 0
    mask = chess.BB_ALL if target is None else chess.BB_SQUARES[target]
    for move in board.generate_pseudo_legal_captures(to_mask=mask):
        score = gain(board, move)
        if score <= best:
            continue
        board.push(move)
        if not king_exposed(board):
            if remaining > 1:
                score -= reply_gain(board, move.to_square, remaining-1)
            best = max(best, score)
        board.pop()
    return best


def select(roots, utilities, native, side, view):
    if not roots:
        return dict(move=native, reason="no completed private roots", actions={})
    worlds = []
    for fen, weight in roots:
        board = referee.FowBoard(fen)
        assert board.turn == (side=="white") and referee.observation(board, board.turn)==view
        assert math.isfinite(weight) and weight >= 0
        balance = sum(VALUE[t]*(len(board.pieces(t, board.turn))-len(board.pieces(t, not board.turn))) for t in range(1,6))
        worlds.append((board,weight,balance))
    menu = set(utilities)
    for board,_,_ in worlds:
        menu.intersection_update(m.uci() for m in referee.fow_moves(board))
    if native not in menu:
        return dict(move=native, reason="historical action outside common menu", actions={})
    mass = sum(w for _,w,_ in worlds)
    metrics = {}
    for uci in sorted(menu):
        score = [0., 0., 0.]
        for board, w, balance in worlds:
            weight = w/mass if mass else 1./len(worlds)
            move = chess.Move.from_uci(uci)
            take = gain(board, move)
            board.push(move)
            exposed = king_exposed(board)
            swing = take - (0 if exposed else reply_gain(board))
            board.pop()
            score[0] += weight*exposed
            # A king-losing world cannot count as a material success.
            score[1] += weight*(exposed or balance+swing <= -3)
            score[2] += weight*max(0,-swing)
        metrics[uci] = dict(kingRisk=score[0], deficitRisk=score[1], expectedDrop=score[2], searchUtility=utilities[uci])
    old = metrics[native]
    allowed = [m for m,row in metrics.items() if row['kingRisk'] <= old['kingRisk']+EPS
               and old['deficitRisk']-row['deficitRisk'] >= .10-EPS]
    if not allowed:
        return dict(move=native,reason="no qualifying risk reduction",actions=metrics)
    def rank(m):
        a=metrics[m]
        return (round(a['deficitRisk'],9),round(a['kingRisk'],9),-round(a['searchUtility'],9),round(a['expectedDrop'],9),m)
    return dict(move=min(allowed,key=rank),reason="lower private material risk",actions=metrics)
