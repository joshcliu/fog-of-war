"""Paired continuation on a recorded completed-empty private belief."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]

import chess
import torch
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.private_teacher.collect import baseline
from research.selfplay.private import PrivateStream, pad_actions


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class HandoffPolicy:
    """Consumes the team's own observation transcript and own previously executed moves."""

    def __init__(self, side, arm, model, seed):
        self.arm = arm
        self.rng = random.Random(seed)
        self.side = side
        self.tracker = ObservationTracker(side)
        if arm == 'student':
            self.model = model
            self.hidden = model.initial_state(1)
            self.stream = PrivateStream(side)
        elif arm not in ('lexical', 'capture'):
            raise ValueError(arm)

    @torch.inference_mode()
    def observe(self, view):
        self.tracker.observe(view)
        if self.arm == 'student':
            self.event = self.stream.observe(view)
            self.hidden, self.spatial = self.model.observe(
                torch.from_numpy(self.event.features.copy())[None], self.hidden)

    def record(self, move):
        self.tracker.record_move(chess.Move.from_uci(move))
        if self.arm == 'student':
            self.stream.record_move(move)

    @torch.inference_mode()
    def choose(self):
        legal = sorted(m.uci() for m in self.tracker.legal_moves())
        if self.arm == 'student':
            assert self.event.own_turn and list(self.event.moves) == legal
            actions, mask = pad_actions([self.event])
            logits, _ = self.model.decision(self.hidden, self.spatial,
                                            torch.from_numpy(actions), torch.from_numpy(mask))
            assert torch.isfinite(logits).all().item()
            move = legal[int(logits[0].argmax())]
        elif self.arm == 'capture':
            move = baseline(self.tracker, 'capture', self.rng)
        else:
            move = legal[0]
        assert move in legal
        return move, legal


def prefix(folder, case):
    side, ply = case['side'], case['ply']
    opp = 'white' if side == 'black' else 'black'
    archived = json.loads((folder / 'referee.json').read_text())
    records = {}
    for name in (side, opp):
        p = json.loads((folder / (name + '-private.json')).read_text())
        records[name] = dict(observations=p['observations'][:ply + 1],
                             ownMoves={k:v for k,v in p['ownMoves'].items() if int(k) < ply})
        if name == side:
            moves = sorted((int(k), v) for k,v in p['decisions'].items())
            exhausted = [k for k,v in moves if v['teacher'] and v['source'] == 'emergency'
                         and v['beliefComplete'] and v['beliefSize'] == 0]
            assert exhausted[0] == ply
            for k,v in moves:
                if k >= ply:
                    assert v['source'] == 'emergency' and v['move'] == min(v['legal'])
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    for n, frame in enumerate(archived['frames'][:ply + 1]):
        assert n == frame['ply'] and outcome(board, reps) is None
        assert board.fen(en_passant='fen') == frame['fen']
        for name, record in records.items():
            assert record['observations'][n] == observation(board, name == 'white')
        if n < ply:
            active = 'white' if board.turn else 'black'
            uci = archived['moves'][n]
            assert records[active]['ownMoves'][str(n)] == uci and chess.Move.from_uci(uci) in fow_moves(board)
            board.push_uci(uci)
            reps[position_key(board)] += 1
    assert board.turn == (side == 'white')
    return board, reps, list(frame['clocks']), records[side], records[opp]


def play(plan, case, folder, model, slots):
    own = case['side'] == 'white'
    other = 'black' if own else 'white'
    parent = ROOT / plan['corpus'] / f"game-{case['parent']:04d}"
    board, reps, clocks, ours, theirs = prefix(parent, case)
    seed = case['seed']
    actor = Actor(dict(python=plan['nativePython'], payload=plan['payload']),
                  other, seed, folder/'opponent', slots)
    log = []
    try:
        restored = actor.call(dict(op='restore', **theirs, seconds=120.), 125.)
        assert restored['transcriptSha256'] == digest(theirs)
        assert restored['observation'] == theirs['observations'][-1]
        assert restored['complete'] and restored['ply'] == restored['endpoint'] == case['ply']
        restore = dict(worlds=restored['worlds'], history=restored['transcriptSha256'],
                       updates=digest(restored['updates']), seconds=restored['restoreSeconds'])
        if not restore['worlds']:
            return dict(spec=case, restore=restore, status='cold opponent empty', moves=[])
        started = time.monotonic()
        player = HandoffPolicy(own, case['arm'], model, seed + 1)
        for n, view in enumerate(ours['observations']):
            player.observe(view)
            if str(n) in ours['ownMoves']:
                player.record(ours['ownMoves'][str(n)])
        accrued = time.monotonic() - started
        while True:
            terminal = outcome(board, reps)
            if terminal:
                return dict(spec=case, restore=restore, status='complete', result=terminal[0],
                            reason=terminal[1], clocks=clocks, moves=log)
            if len(log) == plan['maxSuffixPlies']:
                return dict(spec=case, restore=restore, status='censored', clocks=clocks, moves=log)
            on_turn = board.turn
            ply = len(board.move_stack)
            if log:
                start = time.monotonic()
                player.observe(observation(board, own))
                accrued += time.monotonic()-start
                actor.call(dict(op='observe', observation=observation(board, not own)))
            i = int(not on_turn)
            start = time.monotonic()
            if on_turn == own:
                uci, legal = player.choose()
                player.record(uci)
                elapsed = time.monotonic() - start + accrued
                accrued = 0.
                source = case['arm']
            else:
                reply = actor.call(dict(op='play', clock=clocks[i], increment=2., iterations=None),
                                   min(8., clocks[i] + .35))
                elapsed = time.monotonic()-start
                row = reply['row']
                assert reply['ply'] == ply and reply['observation'] == observation(board,on_turn)
                assert elapsed <= row['budgetSeconds']+.35
                assert not str(row.get('error') or '').startswith('search integrity:')
                uci, legal, source = reply['move'], reply['legal'], row['source']
            assert sorted(legal) == sorted(m.uci() for m in fow_moves(board)) and uci in legal
            assert elapsed < clocks[i], 'Clock forfeit'
            clocks[i] += 2.-elapsed
            log.append(dict(ply=ply, move=uci, seconds=elapsed, source=source))
            board.push_uci(uci)
            reps[position_key(board)] += 1
    finally:
        actor.close()
        with (folder/'partial.json').open('x') as f:
            json.dump(log, f)
