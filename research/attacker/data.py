"""Grouped imitation examples, extracted from private observation streams only."""
import hashlib
import json
from pathlib import Path
import chess
from .policy import PrivateMemory, ROOT

SOURCE = ROOT / 'results/sketch5-belief-capture-2026-10-26/matches'


def replay_rows(replay, side):
    memory = PrivateMemory(side)
    key = 'white' if side else 'black'
    rows = []
    # Only the own-perspective strings are passed into memory. The next own
    # move supplies a training label, never an input or memory update early.
    for ply, frame in enumerate(replay['frames'][:-1]):
        memory.observe(frame[key])
        if (ply % 2 == 0) != side: continue
        move = chess.Move.from_uci(replay['frames'][ply+1]['move'])
        moves, actions = memory.actions()
        if move not in moves: raise ValueError(f'Private legality disagreement at ply {ply}')
        rows.append({'features': memory.features(), 'actions': actions, 'selected': moves.index(move)})
        memory.record_move(move)
    return rows


def dataset():
    splits = {'train': [], 'validation': [], 'test': []}; files = {}; groups = {}
    for seed in range(64001, 64021):
        split = 'train' if seed < 64015 else 'validation' if seed < 64018 else 'test'
        groups[str(seed)] = split
        for color in ('white', 'black'):
            path = SOURCE / str(seed) / 'game' / f'{seed}-{color}.json'
            replay = json.loads(path.read_text())
            if replay.get('failedSide') or replay['result'] == '*':
                raise ValueError('Teacher corpus includes failed game: '+str(path))
            files[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
            for side in (chess.WHITE, chess.BLACK):
                splits[split].extend(replay_rows(replay, side))
    return splits, {'files': files, 'groups': groups,
                    'rows': {name: len(rows) for name, rows in splits.items()},
                    'groupUnit': 'paired seed, both colors and perspectives; all forty games retained'}
