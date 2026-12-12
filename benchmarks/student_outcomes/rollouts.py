"""On-policy data collection. The student interface has only view and own-move inputs."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.private_teacher.collect import baseline
from benchmarks.continuation_value.worker_v3 import Actor
from research.selfplay.private import PrivateStream, pad_actions


class Student:
    def __init__(self, model, side, seed):
        self.model = model
        self.stream = PrivateStream(side)
        self.hidden = model.initial_state(1)
        self.rng = np.random.default_rng(seed)
        self.elapsed = 0.

    @torch.no_grad()
    def observe(self, view):
        started = time.monotonic()
        self.event = self.stream.observe(view)
        self.hidden, self.spatial = self.model.observe(
            torch.from_numpy(self.event.features.copy())[None], self.hidden)
        self.elapsed += time.monotonic() - started

    @torch.no_grad()
    def choose(self):
        started = time.monotonic()
        actions, mask = pad_actions([self.event])
        logits, _ = self.model.decision(self.hidden, self.spatial,
                                        torch.from_numpy(actions), torch.from_numpy(mask))
        probs = logits.softmax(-1)[0].double().numpy()
        probs /= probs.sum()
        choice = int(self.rng.choice(len(probs), p=probs))
        move = self.event.moves[choice]
        self.stream.record_move(move)
        seconds = self.elapsed + time.monotonic() - started
        self.elapsed = 0.
        return move, float(np.log(probs[choice])), seconds


def collect(plan, spec, model, folder, admission):
    side = spec['studentWhite']
    style = spec['opponent']
    seed = spec['seed']
    students = {side: Student(model, side, seed)}
    if style == 'mirror':
        students[not side] = Student(model, not side, seed + 1)
    baseline_stream = PrivateStream(not side) if style == 'capture' else None
    rng = random.Random(seed + 1)
    board = FowBoard()
    repetitions = Counter({position_key(board): 1})
    clocks = {True: 180., False: 180.}
    search = None
    moves = []
    observations = []
    choices = []
    sources = Counter()
    try:
        if style == 'release':
            search = Actor(dict(python=plan['nativePython'], payload=plan['payload']),
                           'black' if side else 'white', seed + 1, folder / 'native', admission)
            initial = observation(board, not side)
            reply = search.call(dict(op='restore', observations=[initial], ownMoves={}, seconds=5.))
            assert reply['observation'] == initial and reply['complete'] and reply['ply'] == 0
        while True:
            terminal = outcome(board, repetitions)
            if terminal:
                break
            if len(moves) >= plan['maxPlies']:
                raise RuntimeError('Maximum data-collection length reached before terminal')
            ply = len(moves)
            seat = board.turn
            views = {s: observation(board, s) for s in (True, False)}
            observations.append(views[side])
            for s, actor in students.items():
                actor.observe(views[s])
            if baseline_stream is not None:
                baseline_stream.observe(views[not side])
            if search and ply:
                search.call(dict(op='observe', observation=views[not side]))
            if seat in students:
                actor = students[seat]
                move, logp, seconds = actor.choose()
                assert set(actor.event.moves) == {m.uci() for m in fow_moves(board)}
                source = 'student' if seat == side else 'mirror'
                if seat == side:
                    choices.append(dict(ply=ply, move=move, logp=logp))
            elif search:
                began = time.monotonic()
                reply = search.call(dict(op='play', clock=clocks[seat], increment=2., iterations=None),
                                    min(8., clocks[seat] + .35))
                seconds = time.monotonic() - began
                row = reply['row']
                assert reply['ply'] == ply and reply['observation'] == views[seat]
                assert set(reply['legal']) == {m.uci() for m in fow_moves(board)}
                assert seconds <= row['budgetSeconds'] + .35
                assert not str(row.get('error') or '').startswith('search integrity:')
                move, source = reply['move'], row['source']
            else:
                began = time.monotonic()
                move = baseline(baseline_stream.tracker, 'capture', rng)
                baseline_stream.record_move(move)
                seconds, source = time.monotonic() - began, 'capture'
            assert seconds < clocks[seat], 'Clock forfeit'
            clocks[seat] += 2. - seconds
            assert move in {m.uci() for m in fow_moves(board)}
            sources[source] += 1
            moves.append(move)
            board.push_uci(move)
            repetitions[position_key(board)] += 1
        result, reason = terminal
        return dict(spec=spec, observations=observations, studentChoices=choices, moves=moves,
                    result=result, reason=reason, sources=dict(sources), clocks=[clocks[True], clocks[False]])
    finally:
        if search:
            search.close()
        with (folder / 'partial.json').open('x') as f:
            json.dump(dict(moves=moves, studentChoices=choices), f)
