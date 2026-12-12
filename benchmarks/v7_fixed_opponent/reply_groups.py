"""Share one target query across sibling moves with identical defender inputs."""
from collections import defaultdict
from dataclasses import dataclass

from benchmarks.v7_alias_attack.local_check import referee


@dataclass(frozen=True)
class DefenderInput:
    view: str
    legal: tuple[str, ...]


def siblings(board, repetitions):
    """One hypothetical parent, defender snapshot, bank and RNG stream per call."""
    groups = defaultdict(list)
    terminal = {}
    for move in referee.fow_moves(board):
        board.push(move)
        key = referee.position_key(board)
        repetitions[key] += 1
        try:
            outcome = referee.outcome(board, repetitions)
            if outcome:
                terminal[move.uci()] = outcome
            else:
                observation = referee.observation(board, board.turn)
                legal = tuple(sorted(m.uci() for m in referee.fow_moves(board)))
                groups[DefenderInput(observation, legal)].append(move.uci())
        finally:
            repetitions[key] -= 1
            if not repetitions[key]:
                del repetitions[key]
            board.pop()
    return dict(groups), terminal


def query_replies(groups, query):
    """query must start from the same pre-move snapshot on each call."""
    replies = {}
    for info, actions in groups.items():
        reply = query(info)
        if reply not in info.legal:
            raise ValueError(f"Illegal reply {reply}")
        replies.update(dict.fromkeys(actions, reply))
    return replies
