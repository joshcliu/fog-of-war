"""A three-ply material exchange game with a shared action for each player's private view."""
from collections import Counter, defaultdict
from math import isfinite
import chess
from referee import FowBoard, fow_moves, observation

PIECE = (0, 1, 3, 3, 5, 9, 0)
DECLINE = ""
ROYAL = 40


def terminal(board, side):
    king = board.king(not board.turn)
    if king is None or board.is_attacked_by(board.turn, king):
        return ROYAL if side == board.turn else -ROYAL
    return None


def material_delta(board, move, side):
    captured = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    gain = PIECE[captured or 0] + (PIECE[move.promotion] - 1 if move.promotion else 0)
    return gain if board.turn == side else -gain


def tactical(board):
    return (move for move in fow_moves(board) if move.promotion or board.is_capture(move))


def shared_policy(menus, maximize):
    # Each menu is the value table at one possible history. A single action must
    # work on every history in the same observed state.
    legal = set.intersection(*(set(menu) for _, menu in menus))
    assert DECLINE in legal
    sign = -1 if maximize else 1
    return min(legal, key=lambda a: (sign * sum(w * menu[a] for w, menu in menus), a))


def action_value(roots, side, action):
    response_sets = defaultdict(list)
    recapture_sets = defaultdict(list)
    outcomes = []
    for fen, weight in roots.items():
        b = FowBoard(fen)
        assert b.turn == side
        b.push(action)
        score = terminal(b, side)
        if score is not None:
            outcomes.append((weight,score))
            continue
        b.pop()
        base = material_delta(b,action,side)
        b.push(action)
        own_view = observation(b,side)
        enemy_view = observation(b,not side)
        responses = {DECLINE:base}
        for reply in tactical(b):
            delta = base + material_delta(b,reply,side)
            b.push(reply)
            score = terminal(b,side)
            if score is None:
                context = (own_view,observation(b,side))
                menu = {DECLINE:delta}
                for follow in tactical(b):
                    value = delta + material_delta(b,follow,side)
                    b.push(follow)
                    end = terminal(b,side)
                    b.pop()
                    menu[follow.uci()] = value if end is None else end
                recapture_sets[context].append((weight,menu))
                responses[reply.uci()] = (context,menu)
            else:
                responses[reply.uci()] = score
            b.pop()
        response_sets[enemy_view].append((weight,responses))
    follow_policy = {k:shared_policy(rows,True) for k,rows in recapture_sets.items()}
    for group in response_sets.values():
        menus = []
        for weight, responses in group:
            values = {m:v if not isinstance(v,tuple) else v[1][follow_policy[v[0]]] for m,v in responses.items()}
            menus.append((weight,values))
        reply = shared_policy(menus,False)
        outcomes.extend((w,menu[reply]) for w,menu in menus)
    assert sum(w for w,_ in outcomes) == sum(roots.values())
    return sum(w*v for w,v in outcomes)/sum(roots.values())


def propose(row, view):
    native = row["move"]
    hold = dict(native=native,move=native,values={},reason="ineligible")
    guard = row.get("kingGuard") or {}
    if (row["source"] != "search" or row["error"] or not guard.get("completed") or not row["roots"]
            or (guard.get("endpoint"),guard.get("digest")) != (row["endpoint"],row["digest"])):
        return hold
    scores, counts = guard["values"], guard["counts"]
    support, risk = counts.get(native,(0,0))
    if support != guard["worlds"] or not support or not isfinite(scores.get(native,float("nan"))):
        return hold
    side = row["ply"]%2 == 0
    roots = Counter(row["roots"])
    possible = set()
    for i,fen in enumerate(roots):
        board = FowBoard(fen)
        assert board.turn == side and observation(board,side) == view
        menu = {m.uci() for m in fow_moves(board)}
        possible = menu if i==0 else possible & menu
    assert native in possible
    alt = [m for m in possible if m!=native and isfinite(scores.get(m,float("nan")))
           and scores[m]>=scores[native]-.25 and counts.get(m,[0,0])[0]==support and counts[m][1]<=risk]
    moves = [native] + sorted(alt,key=lambda m:(-scores[m],m))[:5]
    if len(moves)<2: return hold
    values = {m:action_value(roots,side,chess.Move.from_uci(m)) for m in moves}
    choice = min(moves,key=lambda m:(-values[m],-scores[m],m))
    changed = values[choice]-values[native]>=1.
    return dict(native=native,move=choice if changed else native,values=values,
                reason="exchange" if changed else "retained",guardWorlds=support,
                nativeValues={m:scores[m] for m in moves},danger={m:counts[m][1] for m in moves})
