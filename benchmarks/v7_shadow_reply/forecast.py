"""Replay sampled, private-history-compatible defender transcripts through v7."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import random
import time

from benchmarks.v7_alias_attack.local_check import replay, referee


@dataclass(frozen=True)
class Path:
    board: object
    views: tuple
    own: tuple
    repetitions: tuple
    weight: float


def draw(paths, limit, rng):
    """Systematic weighted resampling, retaining multiplicity in the path weight."""
    total = sum(path.weight for path in paths)
    if not paths:
        return []
    if len(paths) <= limit:
        return [Path(p.board, p.views, p.own, p.repetitions, p.weight / total) for p in paths]
    offset = rng.random()
    selected = Counter()
    index = 0
    cumulative = paths[0].weight / total
    for slot in range(limit):
        mark = (slot + offset) / limit
        while mark >= cumulative and index + 1 < len(paths):
            index += 1
            cumulative += paths[index].weight / total
        selected[index] += 1
    return [Path(paths[i].board, paths[i].views, paths[i].own, paths[i].repetitions, n / limit)
            for i, n in selected.items()]


def successor(path, move, defender, weight):
    board = path.board.copy(stack=False)
    board.push(move)
    key = referee.position_key(board)
    reps = path.repetitions + (key,)
    if referee.outcome(board, Counter(reps)):
        return None
    own = move.uci() if path.board.turn == defender else None
    return Path(board, path.views + (referee.observation(board, defender),),
                path.own + (own,), reps, weight)


def reconstruct(seat, observations, actions, limit, seed):
    """Use our sights at *every* ply and our own committed actions only."""
    us = seat == 'white'
    board = referee.FowBoard()
    assert observations[0] == referee.observation(board, us) and len(actions) + 1 == len(observations)
    paths = [Path(board, (referee.observation(board, not us),), (None,),
                  (referee.position_key(board),), 1.)]
    rng = random.Random(seed)
    for ply, (own, view) in enumerate(zip(actions, observations[1:], strict=True)):
        our_turn = (ply % 2 == 0) == us
        assert our_turn == (own is not None)
        survivors = []
        for path in paths:
            legal = referee.fow_moves(path.board)
            options = [move for move in legal if move.uci() == own] if our_turn else legal
            weight = path.weight if our_turn else path.weight / max(1, len(legal))
            for move in options:
                after = path.board.copy(stack=False)
                after.push(move)
                if referee.observation(after, us) != view:
                    continue
                child = successor(path, move, not us, weight)
                if child is not None:
                    survivors.append(child)
        paths = draw(survivors, limit, rng)
        if not paths:
            break
    return paths


class Queries:
    def __init__(self, brain, engine, env, seed):
        self.brain, self.engine, self.env, self.seed = brain, engine, env, seed
        self.cache = {}
        self.calls = 0

    def reply(self, path, seat):
        # Equivalent transcripts share a worker decision. The synthetic clock is
        # constant throughout; neither the true defender bank nor its seed is known.
        key = (seat, path.views, path.own)
        if key in self.cache:
            return self.cache[key]
        bank = 180.
        frames = [{seat: v, 'clocks': [bank, bank], 'move': m}
                  for v, m in zip(path.views, path.own, strict=True)] + [{}]
        digest = hashlib.sha256(repr(key).encode()).digest()
        seed = (self.seed + int.from_bytes(digest[:4], 'big')) % (2**31 - 1)
        rows = replay(self.brain, self.engine, self.env, seed, frames, seat, len(path.views))
        assert rows[-1]['ply'] == len(path.views) - 1
        choice = rows[-1]['move']
        self.cache[key] = choice
        self.calls += 1
        return choice


def forecast(paths, us, move, panel, seed, queries):
    """Forecast before playing move; each surviving path supplies its defender view."""
    started = time.monotonic()
    worlds = draw(paths, panel, random.Random(seed))
    totals = Counter()
    votes, uniform = Counter(), Counter()
    calls_before = queries.calls
    for path in worlds:
        legal = {m.uci(): m for m in referee.fow_moves(path.board)}
        if move not in legal:
            raise ValueError('Candidate choice illegal on a retained world')
        child = successor(path, legal[move], not us, path.weight)
        if child is None:
            totals['terminalMass'] += path.weight
            continue
        replies = referee.fow_moves(child.board)
        seat = 'black' if us else 'white'
        choice = queries.reply(child, seat)
        assert choice == '-' or choice in {r.uci() for r in replies}
        if choice == '-':
            totals['refusedMass'] += path.weight
        for r in replies:
            mass = path.weight / len(replies)
            uniform[r.uci()] += mass
            if choice == '-':
                votes[r.uci()] += mass
            b = child.board
            b.push(r)
            loses = b.is_attacked_by(us, b.king(not us))
            b.pop()
            if loses:
                totals['uniformCapture'] += mass
                totals['v7Capture'] += path.weight * (1 if choice == r.uci() else 0) if choice != '-' else mass
        if choice != '-':
            votes[choice] += path.weight
    return dict(votes=dict(votes), uniform=dict(uniform), metrics=dict(totals),
                roots=len(worlds), calls=queries.calls-calls_before, seconds=time.monotonic()-started)
