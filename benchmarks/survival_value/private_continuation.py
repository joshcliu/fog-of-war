"""Roll out a frozen policy on both seats' reconstructed private histories."""
from collections import Counter
from copy import copy
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from research.full_menu_player import private_view, move_features


class Seat:
    def __init__(self, white):
        self.white = white
        self.tracker = ObservationTracker(white)
        self.memory = np.zeros(64, dtype=np.uint8)

    def update(self, text):
        self.tracker.observe(text)
        self.view = private_view(text, self.white)
        self.memory = np.where(self.view, self.view, self.memory)

    def clone(self):
        result = copy(self)
        result.tracker = copy(self.tracker)
        return result

    def action(self, model, ply, draw):
        moves = sorted(self.tracker.legal_moves(), key=lambda m:m.uci())
        flip = 0 if self.white else 56
        keys = move_features(self.view, np.array([m.from_square ^ flip for m in moves]),
                             np.array([m.to_square ^ flip for m in moves]),
                             np.array([(m.promotion or 1)-1 for m in moves]))
        state = model.states(self.view, self.memory, True, ply)[0]
        logits = model.policy(state, keys)
        weights = np.exp(logits.astype(float)-max(logits))
        return moves[min(len(moves)-1,int(np.searchsorted(np.cumsum(weights),draw*sum(weights))))]


def decode(code):
    return chess.Move(code&63, (code>>6)&63, (code>>12) or None)


def observe_both(board, seats):
    for seat in seats:
        seat.update(observation(board, seat.white))


def reconstruct(case, packed, endpoint_fen, cache, branch_points):
    board = FowBoard()
    seats = [Seat(False), Seat(True)]
    own = case['side']=='white'
    counts = Counter([position_key(board)])
    assert len(packed) == len(case['observations'])-1
    codes=tuple(packed)
    start=0
    for depth in range(len(codes),0,-1):
        prefix=codes[:depth]
        if prefix in cache:
            cached, reason=cache[prefix]
            if reason:return None, reason
            prev,views,reps=cached
            board,seats,counts=prev.copy(stack=False),[s.clone() for s in views],reps.copy()
            start=depth
            break
    for ply in range(start,len(packed)+1):
        prefix=codes[:ply]
        # Cached prefixes include observation and liveness through this exact ply.
        if not (ply==start and start):
            observe_both(board,seats)
            reason=None
            if seats[int(own)].tracker.current != case['observations'][ply]:
                reason='inconsistent private observation'
            elif outcome(board,counts):
                reason='past terminal prefix'
            if reason:
                if prefix in branch_points:cache[prefix]=None,reason
                return None,reason
            if prefix in branch_points:
                cache[prefix]=(board.copy(stack=False),[s.clone() for s in seats],counts.copy()),None
        if ply==len(packed):
            break
        move = decode(packed[ply])
        if move not in fow_moves(board):
            return None, 'referee-illegal historical move'
        if board.turn == own:
            assert move.uci()==case['ownMoves'][str(ply)]
        seats[int(board.turn)].tracker.record_move(move)
        board.push(move)
        counts[position_key(board)] += 1
    archived = FowBoard(endpoint_fen)
    assert (board.board_fen(), board.turn, board.castling_rights, board.ep_square, board.halfmove_clock, board.fullmove_number)==(
        archived.board_fen(),archived.turn,archived.castling_rights,archived.ep_square,archived.halfmove_clock,archived.fullmove_number)
    assert board.turn==own
    return (board, seats, counts), None


def simulate(context, initial_action, draws, model):
    board, seats, counts = context
    board, seats, counts = board.copy(stack=False), [s.clone() for s in seats], counts.copy()
    perspective=board.turn
    ply=(board.fullmove_number-1)*2 + int(not board.turn)
    for step in range(len(draws)+1):
        seat=seats[int(board.turn)]
        move = chess.Move.from_uci(initial_action) if step==0 else seat.action(model,ply,draws[step-1])
        assert move in seat.tracker.legal_moves() and move in fow_moves(board)
        seat.tracker.record_move(move)
        board.push(move); ply+=1
        counts[position_key(board)]+=1
        end=outcome(board,counts)
        if end:
            pts=.5 if end[0]=='1/2-1/2' else float((end[0]=='1-0')==perspective)
            return dict(value=pts,terminal=end[1],steps=step+1)
        observe_both(board,seats)
    # The frozen network was trained on final points from the represented seat's perspective.
    # Each head sees only its own view and remembered sightings. Average their point estimates.
    values=[]
    for s in seats:
        state=model.states(s.view,s.memory,board.turn==s.white,ply)
        pts=(1+float(model.values(state)[0]))/2
        values.append(pts if s.white==perspective else 1-pts)
    return dict(value=sum(values)/2,terminal=None,steps=len(draws)+1)
