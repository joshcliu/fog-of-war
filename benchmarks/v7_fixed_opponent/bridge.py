"""Enumerate private histories conditional on a specific hypothesized search board."""
from dataclasses import dataclass

from benchmarks.v7_fixed_opponent.linked_replies import fen
from benchmarks.v7_shadow_reply.forecast import Path, referee, successor


@dataclass
class Bridge:
    complete: bool
    paths: list
    expanded: int
    pruned: int


def reconstruct(seat, sights, own, endpoint, max_expansions):
    """An incomplete enumeration supplies no probabilities or partial histories."""
    us = seat == 'white'
    start = referee.FowBoard()
    target = referee.FowBoard(endpoint)
    if len(own)+1!=len(sights) or start.ply()!=0 or target.ply()!=len(own):
        raise ValueError('Endpoint ply and private timeline differ')
    if sights[0]!=referee.observation(start,us) or max_expansions<0:
        raise ValueError('Invalid initial state or budget')
    if any(((ply%2==0)==us)!=(action is not None) for ply,action in enumerate(own)):
        raise ValueError('Invalid private action order')
    if referee.observation(target,us)!=sights[-1]:
        return Bridge(True,[],0,1)
    goal = [[target.pieces_mask(t,side) for t in range(1,7)] for side in (False,True)]
    start_pawns = target.pawns & (0xff00 & target.occupied_co[True] |
                                  (0xff<<48) & target.occupied_co[False])
    solutions=[]
    expanded=pruned=0
    def viable(board, remaining):
        if target.castling_rights & ~board.castling_rights:
            return False
        if start_pawns & ~(board.pawns & ((0xff00 & board.occupied_co[True]) |
                                         ((0xff<<48) & board.occupied_co[False]))):
            return False
        # Either every future move increments the clock, or the last reset
        # lies within the remaining plies.
        if target.halfmove_clock!=board.halfmove_clock+remaining and target.halfmove_clock>=remaining:
            return False
        for side in (False,True):
            available=(remaining+int(board.turn==side))//2
            lost=board.occupied_co[side].bit_count()-target.occupied_co[side].bit_count()
            if lost<0 or lost>remaining-available:
                return False
            arrivals=sum((mask & ~board.pieces_mask(t,side)).bit_count()
                         for t,mask in enumerate(goal[side],1))
            # A castle may put two pieces on needed squares in one move.
            # A promotion puts one new piece on its destination.
            castle=int(bool(board.castling_rights & board.occupied_co[side]))
            if arrivals>available+castle:
                return False
        return True

    def explore(path,ply):
        nonlocal expanded,pruned
        if ply==len(own):
            if fen(path.board)==endpoint:
                solutions.append(path)
            return True
        if expanded>=max_expansions:
            return False
        expanded+=1
        legal=list(referee.fow_moves(path.board))
        hidden=own[ply] is None
        weight=path.weight/len(legal) if hidden and legal else path.weight
        for move in legal:
            if not hidden and move.uci()!=own[ply]:
                continue
            board=path.board.copy(stack=False)
            board.push(move)
            if not viable(board,len(own)-ply-1):
                pruned+=1
                continue
            if referee.observation(board,us)!=sights[ply+1]:
                continue
            child=successor(path,move,not us,weight)
            if child is not None and not explore(child,ply+1):
                return False
        return True

    start_path=Path(start,(referee.observation(start,not us),),(None,),
                    (referee.position_key(start),),1.)
    complete=explore(start_path,0)
    return Bridge(complete,solutions if complete else [],expanded,pruned)
