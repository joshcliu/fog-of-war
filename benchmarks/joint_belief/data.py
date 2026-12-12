"""Separate private feature export and referee-only placement supervision."""
from copy import deepcopy

import numpy as np
import torch

from research.selfplay.joint_belief import Constraints, InventoryStream
from benchmarks.public_policy.review import verify_game


def export_private(replay, side, *, stop_ply=None):
    if side not in ('white', 'black'):
        raise ValueError('Expected player perspective')
    stream = InventoryStream(side == 'white')
    features, totals, decisions = [], [], []
    for ply, frame in enumerate(replay['frames'][:-1]):
        if stop_ply is not None and ply > stop_ply:
            break
        event = stream.observe(frame[side])
        features.append(event.features)
        totals.append(stream.enemy_total)
        if event.own_turn:
            decisions.append(ply)
        if stop_ply == ply:
            break
        if event.own_turn:
            # No opponent move, truth, result, opponent identity or clock enters
            # the representation. Our executed action arrives after this event.
            stream.record_move(replay['frames'][ply + 1]['move'])
    return dict(features=np.asarray(features, dtype=np.bool_),
                enemy_totals=np.asarray(totals, dtype=np.int64),
                decisions=np.asarray(decisions, dtype=np.int64))


def targets_after_export(replay, side, private):
    """Truth may label a frozen exported input, never manufacture its features."""
    targets = []
    ours = side == 'white'
    symbols = 'pnbrqk' if ours else 'PNBRQK'
    for ply in private['decisions']:
        target = np.zeros(64, dtype=np.int64)
        for square, piece in enumerate(replay['frames'][ply]['board']):
            if piece in symbols:
                target[square if ours else square ^ 56] = symbols.index(piece) + 1
        assert np.count_nonzero(target) == private['enemy_totals'][ply]
        targets.append(target)
    result = np.asarray(targets, dtype=np.int64).reshape(-1, 64)
    if len(result):
        features = torch.tensor(private['features'][private['decisions']], dtype=torch.float32)
        facts = Constraints.from_private(features, private['enemy_totals'][private['decisions']])
        facts.masks(torch.from_numpy(result))
    return result


def audit_export(replay, side):
    rules = verify_game(replay)
    private = export_private(replay, side)
    targets = targets_after_export(replay, side, private)
    sanitized = deepcopy(replay)
    sanitized['result'] = sanitized['reason'] = sanitized['id'] = 'hidden'
    sanitized['whitePlayerId'] = sanitized['blackPlayerId'] = 'hidden'
    for ply, frame in enumerate(sanitized['frames']):
        frame['board'] = '!'
        frame['black' if side == 'white' else 'white'] = '!'
        frame['clocks'] = [-1, -1]
        if ply and (((ply - 1) % 2 == 0) != (side == 'white')):
            frame['move'] = 'hidden'
    redacted = export_private(sanitized, side)
    assert all(np.array_equal(private[k], redacted[k]) for k in private)
    for ply in sorted(set(private['decisions'][[0, len(targets)//2, -1]].tolist())) if len(targets) else []:
        prefix = export_private(replay, side, stop_ply=ply)
        assert np.array_equal(prefix['features'], private['features'][:ply + 1])
        assert np.array_equal(prefix['enemy_totals'], private['enemy_totals'][:ply + 1])
        assert np.array_equal(prefix['decisions'], private['decisions'][private['decisions'] <= ply])
    return private, targets, dict(rules=rules, decisions=len(targets), privateRedactionPassed=True,
                                 futurePrefixPassed=True, refereeUsedOnlyForAuditAndTargets=True)
