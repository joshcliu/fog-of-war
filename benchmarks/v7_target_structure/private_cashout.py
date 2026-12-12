"""Price a common tactical continuation on weighted worlds from a private search."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from benchmarks.v7_target_structure.concealed_material import material_gain, ref


@dataclass
class Continuation:
    # All cases within one call share the actor's prior private transcript and setup move.
    weight: float
    sight_after_setup: str
    board: ref.FowBoard       # After the hypothesized defender reply, actor to move.
    repetitions: Counter      # Includes this position and the preceding trajectory.
    net_before_capture: int   # Net material since the actor's chosen setup.


def after_reply(parent, prior, setup, reply, weight):
    """Materialize a hypothetical line. The caller separately prices terminal branches."""
    board=parent.copy(stack=False)
    counts=prior.copy()
    actor=board.turn
    if counts[ref.position_key(board)]<1 or ref.outcome(board,counts) is not None:
        raise ValueError('expected a live root with its repetition history')
    move=board.parse_uci(setup)
    net=material_gain(board,move)
    board.push(move)
    counts[ref.position_key(board)]+=1
    if ref.outcome(board,counts) is not None:
        raise ValueError('terminal setup')
    after_setup=ref.observation(board,actor)
    response=board.parse_uci(reply)
    net-=material_gain(board,response)
    board.push(response)
    counts[ref.position_key(board)]+=1
    if ref.outcome(board,counts) is not None:
        raise ValueError('terminal opponent reply')
    return Continuation(weight,after_setup,board,counts,net)


def captures(case):
    board = case.board
    if case.repetitions[ref.position_key(board)] < 1 or ref.outcome(board,case.repetitions) is not None:
        raise ValueError('expected a live endpoint with its repetition history')
    choices = {}
    menu = ref.fow_moves(board)
    for move in menu:
        if board.piece_type_at(move.to_square) not in (ref.chess.KNIGHT,ref.chess.BISHOP,ref.chess.ROOK,ref.chess.QUEEN):
            continue
        gross = case.net_before_capture + material_gain(board,move)
        board.push(move)
        try:
            # This capture precludes an earlier occurrence of the resulting material/pawn state.
            if ref.outcome(board,Counter({ref.position_key(board):1})) is None:
                opposing_gain = max(material_gain(board,m) for m in ref.fow_moves(board))
                choices[move.uci()] = gross - opposing_gain
        finally:
            board.pop()
    return frozenset(m.uci() for m in menu), choices


def continuation_value(cases):
    """Return optional material gain, with one decision per future private sight.

    A zero is the option to leave the decision to the ordinary search. The units are
    pieces of material available to capture. This is a search feature, not a value
    for winning the game. Terminal branches must be evaluated by the caller.
    """
    if not cases or any(not math.isfinite(c.weight) or c.weight<0. for c in cases):
        raise ValueError('invalid world weights')
    grouped = defaultdict(list)
    total = sum(c.weight for c in cases)
    if total<=0. or not math.isfinite(total) or len({c.board.turn for c in cases})!=1:
        raise ValueError('expected positive mass on one decision seat')
    for case in cases:
        if case.weight:
            key = (case.sight_after_setup,ref.observation(case.board,case.board.turn))
            menu, utilities = captures(case)
            grouped[key].append((case.weight/total,menu,utilities))
    shared = oracle = 0.
    policy = {}
    for key, worlds in grouped.items():
        menu=worlds[0][1]
        if any(actions!=menu for _,actions,_ in worlds):
            raise ValueError('same private input has inconsistent legal moves')
        common=set.intersection(*(set(utilities) for _,_,utilities in worlds))
        move=None
        gain=0.
        for action in sorted(common):
            value=sum(w*utilities[action] for w,_,utilities in worlds)
            if value>gain:
                move,gain=action,value
        policy[key]=move
        shared+=gain
        oracle+=sum(w*max([0.,*utilities.values()]) for w,_,utilities in worlds)
    if shared>oracle+1e-9:
        raise ArithmeticError('private continuation exceeds full-information value')
    return shared,oracle,policy
