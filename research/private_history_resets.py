"""Training-only resets over hidden trajectories that look identical to one Fog of War player."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass

from referee import FowBoard, fow_moves, observation, outcome, position_key


def legal_menu(board):
    return tuple(sorted(m.uci() for m in fow_moves(board)))


@dataclass
class TrainingState:
    board: FowBoard
    repetitions: Counter
    white: dict
    black: dict

    def player_input(self, side):
        return self.white if side == "white" else self.black


def restore(frames, ply, suffix):
    """The simulator owns this state. Each playing seat receives only its own dictionary."""
    if len(suffix) != 3 or not 3 <= ply < len(frames):
        raise ValueError("expected a three-ply suffix and a recorded clock at its endpoint")
    board = FowBoard()
    repetitions = Counter({position_key(board): 1})
    seats = {color: dict(side=color, observations=[], ownMoves={}) for color in ("white","black")}
    for step in range(ply + 1):
        for name, player in seats.items():
            player["observations"].append(observation(board, name == "white"))
        if outcome(board, repetitions) is not None:
            raise ValueError("training reset crossed a terminal position")
        if step == ply:
            for i, player in enumerate(seats.values()):
                player["clock"] = frames[step]["clocks"][i]
            return TrainingState(board, repetitions, seats["white"], seats["black"])
        move = frames[step+1]["move"] if step < ply-3 else suffix[step-ply+3]
        if move not in legal_menu(board):
            raise ValueError(f"illegal reset move {move} at ply {step}")
        seats["white" if board.turn else "black"]["ownMoves"][str(step)] = move
        board.push_uci(move)
        repetitions[position_key(board)] += 1


@contextmanager
def after(board, reps, move):
    board.push(move)
    key = position_key(board)
    reps[key] += 1
    try:
        yield
    finally:
        reps[key] -= 1
        if not reps[key]:
            del reps[key]
        board.pop()


def enumerate_histories(frames, ply, side):
    """Enumerate the conditional distribution for two uniform legal enemy moves."""
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    for f in frames[1:ply-2]:
        board.push_uci(f["move"])
        reps[position_key(board)] += 1
    assert len(board.move_stack) == ply-3 and board.turn != (side == "white")
    actual = [frame["move"] for frame in frames[ply-2:ply+1]]
    reference = board.copy()
    reference.push_uci(actual[0])
    intermediate_menu = legal_menu(reference)
    reference.push_uci(actual[1])
    reference.push_uci(actual[2])
    final_menu = legal_menu(reference)
    views = [frame[side] for frame in frames[ply-2:ply+1]]
    branches = []
    first_moves = list(fow_moves(board))
    for first in first_moves:
        with after(board,reps,first):
            if observation(board,side=="white") != views[0] or outcome(board,reps) or legal_menu(board) != intermediate_menu:
                continue
            own = board.parse_uci(actual[1])
            with after(board,reps,own):
                if observation(board,side=="white") != views[1] or outcome(board,reps):
                    continue
                replies = list(fow_moves(board))
                prior = 1. / (len(first_moves)*len(replies))
                for second in replies:
                    with after(board,reps,second):
                        if observation(board,side=="white") != views[2] or outcome(board,reps) or legal_menu(board) != final_menu:
                            continue
                        branches.append(dict(moves=[first.uci(),actual[1],second.uci()],
                            fen=board.fen(en_passant="fen",promoted=True), prior=prior))
    mass = sum(b["prior"] for b in branches)
    assert sum(b["moves"] == actual for b in branches) == 1 and 0. < mass <= 1. + 1e-10
    for branch in branches:
        branch["weight"] = branch.pop("prior") / mass
    assert abs(sum(b["weight"] for b in branches)-1.) < 1e-10
    return branches, mass
