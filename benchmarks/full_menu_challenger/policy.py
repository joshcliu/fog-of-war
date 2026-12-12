"""Propose from the full legal menu, then compare plans through the next private view."""
from collections import Counter, defaultdict
from math import isfinite
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.exchange_branches.proposal import VALUE, captured, exposed, line, promotion_gain

ROYAL = 40
ORDER = {4: -1, 0: 0, 1: 1, 2: 2, 3: 3}


def finish(b, mover):
    if b.king(not mover) is None:
        return ROYAL
    if exposed(b, mover):
        return -ROYAL
    return None


def step_value(b, move):
    """Material change and positional risk immediately after the mover's action."""
    side = b.turn
    gain = captured(b, move) + promotion_gain(move)
    b.push(move)
    try:
        end = finish(b, side)
        if end is not None:
            return end, False
        give_attack = b.is_attacked_by(side, b.king(not side))
        attackers = b.attackers(not side, move.to_square)
        risk = 0
        if attackers:
            cost = VALUE[b.piece_type_at(move.to_square)]
            defended = b.is_attacked_by(side, move.to_square)
            # A king on a defended target can be taken in Fog of War.
            cheapest = min(ROYAL if b.piece_type_at(s) == chess.KING else VALUE[b.piece_type_at(s)]
                           for s in attackers)
            risk = max(0, cost - cheapest) if defended else cost
        return gain-risk, give_attack
    finally:
        b.pop()


def menu(worlds):
    moves = set(fow_moves(worlds[0]))
    assert moves and all(moves == set(fow_moves(b)) for b in worlds[1:])
    return sorted(moves,key=chess.Move.uci)


def common_menu(worlds):
    moves = set(fow_moves(worlds[0]))
    for b in worlds[1:]:
        moves.intersection_update(fow_moves(b))
    return sorted(moves,key=chess.Move.uci)


def best_move(worlds, moves):
    def priority(m):
        scores = [step_value(b,m) for b in worlds]
        return (-sum(s[0] for s in scores),-sum(s[1] for s in scores),m.uci())
    return min(moves,key=priority)


def forecast(fens, action, side):
    """Share both players' decisions within their own simulated observation histories."""
    reply_views = defaultdict(list)
    totals = dict(take=0., quiet=0.)
    # All worlds share the focal private history before action. Preserve own view after our move.
    for fen in fens:
        b = FowBoard(fen)
        gain = captured(b,action) + promotion_gain(action)
        b.push(action)
        value = finish(b,side)
        if value is None:
            reply_views[observation(b,not side)].append((b,gain,observation(b,side)))
        else:
            for mode in totals:
                totals[mode] += value
    next_views = {mode:defaultdict(list) for mode in totals}
    for group in reply_views.values():
        worlds = [x[0] for x in group]
        actions = common_menu(worlds)
        if not actions: return None
        b0 = worlds[0]
        wins = [m for m in actions if m.to_square==b0.king(side)]
        taking = [m for m in actions if b0.is_capture(m) or m.promotion]
        quiet = [m for m in actions if m not in taking]
        for mode,subset in [('take',taking),('quiet',quiet)]:
            reply = best_move(worlds,wins or subset or actions)
            for before, prior, own_view in group:
                b = before.copy(stack=False)
                net = prior - captured(b,reply) - promotion_gain(reply)
                b.push(reply)
                end = finish(b, not side)
                if end is not None:
                    totals[mode] -= end
                else:
                    next_views[mode][own_view,observation(b,side)].append((b,net))
    for mode,views in next_views.items():
        for group in views.values():
            worlds = [x[0] for x in group]
            moves = common_menu(worlds)
            if not moves: return None
            reply = best_move(worlds,moves)
            for b,net in group:
                value,_ = step_value(b,reply)
                totals[mode] += value if abs(value)==ROYAL else net+value
    return {m:v/len(fens) for m,v in totals.items()}


def propose(row,view):
    guard=row.get('kingGuard') or {}
    native=row['move']
    keep=dict(native=native,move=native,reason='ineligible')
    if (row['source']!='search' or row['error'] or len(row['roots'])<8 or not guard.get('completed') or
        (guard.get('endpoint'),guard.get('digest'))!=(row['endpoint'],row['digest'])):
        return keep
    fens=row['roots']
    worlds=[FowBoard(fen) for fen in fens]
    side=row['ply']%2==0
    assert all(b.turn==side and observation(b,side)==view for b in worlds)
    initial=chess.Move.from_uci(native)
    base=[ORDER[line(b,initial)[0]] for b in worlds]
    if not any(x in (1,2) for x in base):
        return dict(keep,reason='no heavy capture')
    moves=menu(worlds)
    assert initial in moves
    total=guard['worlds']
    counts=guard['counts']
    if counts.get(native,[0,0])[0]!=total or not total:
        return keep
    offers=[]
    for m in moves:
        key=m.uci()
        support,risk=counts.get(key,(0,0))
        if m==initial or support!=total or risk>counts[native][1]:
            continue
        gains=0
        for b,old in zip(worlds,base,strict=True):
            new=ORDER[line(b,m)[0]]
            if new>old:break
            gains+=new<old
        else:
            if gains:
                score=guard['values'].get(key)
                offers.append((score if score is not None and isfinite(score) else float('-inf'),gains,key))
    if not offers:
        return dict(keep,reason='no dominating alternative')
    score,improved,offer=min(offers,key=lambda o:(-o[0],-o[1],o[2]))
    original=forecast(fens,initial,side)
    alternative=forecast(fens,chess.Move.from_uci(offer),side)
    if original is None or alternative is None:
        return dict(keep,reason='no common simulated continuation')
    qualifies=alternative['take']>original['take'] and alternative['quiet']>=original['quiet']
    return dict(native=native,move=offer if qualifies else native,offer=offer,
                reason='changed' if qualifies else 'native retained after lookahead',
                worlds=len(worlds),legal=len(moves),offers=len(offers),strictlyImprovedRoots=improved,
                nativeScore=guard['values'].get(native),offerScore=score if isfinite(score) else None,
                broadDanger=[counts[native][1],counts[offer][1]],baseClasses=dict(Counter(base)),
                nativeForecast=original,alternativeForecast=alternative)
