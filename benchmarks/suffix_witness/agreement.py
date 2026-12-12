"""A private move recommendation and a stopping rule for a recovering search."""
from collections import defaultdict
import time

import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.private_reply_value.probe import capture_choice, VALUES


def gain(board, move):
    piece = board.piece_at(move.to_square)
    value = VALUES[piece.symbol().lower()] if piece else int(board.is_en_passant(move))
    return value + (VALUES[chess.piece_symbol(move.promotion)] - 1 if move.promotion else 0)


def scores(fen, own_view, menu, end):
    """Use the same private capture policy on indistinguishable follow-up observations."""
    board = FowBoard(fen)
    white = board.turn
    legal = {m.uci():m for m in fow_moves(board)}
    if observation(board,white)!=own_view or set(legal)!=set(menu):
        raise ValueError("Recovered board disagrees with the current observation or legal menu")
    values = {}
    for name, move in legal.items():
        if time.monotonic() >= end:
            return None
        value = gain(board,move)
        board.push(move)
        if board.king(not white) is None:
            values[name] = (0,100)
            board.pop()
            continue
        danger = board.is_attacked_by(not white,board.king(white))
        if danger:
            values[name] = (1,-100)
        else:
            replies = fow_moves(board)
            if replies:
                response = chess.Move.from_uci(capture_choice(observation(board,not white),[m.uci() for m in replies]))
                value -= gain(board,response)
                board.push(response)
                if board.is_attacked_by(white,board.king(not white)):
                    value = 100
                else:
                    next_moves = fow_moves(board)
                    if next_moves:
                        follow = chess.Move.from_uci(capture_choice(observation(board,white),[m.uci() for m in next_moves]))
                        value += gain(board,follow)
                    else:
                        value = -100
                board.pop()
            else:
                value = 100
            values[name] = (0,value)
        board.pop()
    return values


def pick(fens, cache, original):
    if not fens:
        return None
    totals = {name:(sum(cache[f][name][0] for f in fens),sum(cache[f][name][1] for f in fens))
              for name in cache[fens[0]]}
    ranked = sorted(totals,key=lambda m:(totals[m][0],-totals[m][1],m!=original,m))
    best = ranked[0]
    # A tie among quiet moves is not evidence for early publication.
    runners = [totals[m][1] for m in ranked[1:] if totals[m][0]==totals[best][0]]
    margin = (totals[best][1]-max(runners))/len(fens) if runners else 200.
    return dict(move=best, exposures=totals[best][0], margin=margin, worlds=len(fens))


def decision(witnesses, view, legal, original, cache, end):
    if not witnesses:
        return None
    families = defaultdict(list)
    for fen, ancestor, path in witnesses:
        if time.monotonic()>=end:
            return None
        if fen not in cache:
            value = scores(fen,view,legal,end)
            if value is None:
                return None
            cache[fen] = value
        # Group descendants from the same checkpoint board and first hidden reply.
        # At the enumerator's checkpoint the side-to-move is encoded in the FEN.
        first = int(FowBoard(ancestor).turn == FowBoard(fen).turn)
        families[(ancestor,tuple(path[first]) if len(path)>first else ())].append(fen)
    halves = [[],[]]
    for _,fens in sorted(families.items(),key=lambda item:(-len(item[1]), item[0])):
        min(halves,key=len).extend(sorted(fens))
    final = pick(halves[0]+halves[1],cache,original)
    groups = [pick(h,cache,original) for h in halves]
    agreed = all(g and g["worlds"]>=2 and g["exposures"]==0 and g["margin"]>=.5 and
                 g["move"]==final["move"] for g in groups)
    return dict(choice=final, halves=groups, lineages=len(families), agreed=agreed)
