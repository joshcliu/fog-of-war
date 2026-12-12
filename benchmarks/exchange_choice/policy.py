"""Propose the highest native-ranked move that improves a two-ply private exchange."""
from collections import Counter, defaultdict
from math import isfinite

import chess
from referee import FowBoard, observation, fow_moves
from research.private_material_exchange import DECLINE, material_delta, shared_policy, tactical, terminal


def profile(worlds, action, side):
    groups = defaultdict(list)
    scores = {}
    triggered = False
    for fen, weight, board in worlds:
        gain = material_delta(board, action, side)
        triggered |= board.is_capture(action)
        board.push(action)
        try:
            value = terminal(board, side)
            if value is not None:
                scores[fen] = value
                continue
            menu = {DECLINE: gain}
            for reply in tactical(board):
                triggered |= board.piece_type_at(reply.to_square) in (chess.ROOK, chess.QUEEN)
                post = gain + material_delta(board, reply, side)
                board.push(reply)
                end = terminal(board, side)
                board.pop()
                menu[reply.uci()] = post if end is None else end
            groups[observation(board, not side)].append((fen, weight, menu))
        finally:
            board.pop()
    for group in groups.values():
        response = shared_policy([(weight, menu) for _, weight, menu in group], False)
        scores.update((fen, menu[response]) for fen, _, menu in group)
    return scores, triggered


def propose(row):
    guard = row.get('kingGuard') or {}
    if row['source'] != 'search' or row['error'] or not row['roots'] or not guard.get('completed'):
        return None
    assert (guard['endpoint'],guard['digest']) == (row['endpoint'],row['digest'])
    move = row['move']
    if guard['output'] != move:
        return None  # A later release check supplied a different committed action.
    values, counts, support = guard['values'], guard['counts'], guard['worlds']
    if not support or move not in values or counts[move][0] != support:
        return None
    worlds = [(fen,w,FowBoard(fen)) for fen,w in Counter(row['roots']).items()]
    side = row['ply']%2 == 0
    view = observation(worlds[0][2], side)
    menu = set(fow_moves(worlds[0][2]))
    assert all(b.turn == side and observation(b,side)==view and set(fow_moves(b))==menu for _,_,b in worlds)
    native = chess.Move.from_uci(move)
    assert native in menu
    baseline, triggered = profile(worlds, native, side)
    if not triggered:
        return None
    high = max(values.values())
    for name in sorted(values,key=lambda m:(-values[m],m)):
        other = chess.Move.from_uci(name)
        if (name==move or not isfinite(values[name]) or high-values[name]>.2 or other not in menu
                or counts[name][0]!=support or counts[name][1]>counts[move][1]):
            continue
        trial,_ = profile(worlds, other, side)
        differences = [(trial[fen]-baseline[fen],w) for fen,w,_ in worlds]
        if min(x for x,_ in differences)>=0 and any(x>0 for x,_ in differences):
            return dict(native=move,alternative=name,nativeValues=[values[m] for m in (move,name)],
                        guardWorlds=support,risk=[counts[m][1] for m in (move,name)],
                        roots=len(row['roots']),strictRoots=sum(w for x,w in differences if x>0),
                        meanGain=sum(x*w for x,w in differences)/len(row['roots']),
                        observation=view,digest=row['digest'])
    return None
