"""Private capture-ledger export for paired inventory-conditioned learning.

Features and historical captures are sealed before referee labels are read.
The stored masks are teacher-prefix constraints, not extra observations: a
mask at square i may use only public/private facts and labels before square i.
"""
from copy import deepcopy

import numpy as np
import torch

from benchmarks.joint_belief.data import audit_export as audit_parent, targets_after_export
from benchmarks.joint_belief.inventory_review import captures_before, possible
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.inventory_feasibility import HistoryInventory, InventoryFacts
from research.selfplay.joint_belief import Constraints


def capture_counts(captures):
    """P,N,B0,B1,R,Q,K; bishop colors use physical, not canonical, squares."""
    counts = np.zeros(7, dtype=np.int64)
    for piece, color in captures:
        if piece not in 'pnbrqk' or color not in (0, 1):
            raise ValueError('Invalid private capture')
        index = 2 + color if piece == 'b' else {'p': 0, 'n': 1, 'r': 4, 'q': 5, 'k': 6}[piece]
        counts[index] += 1
    return counts


def facts_from_private(private, side, plies=None):
    if side not in ('white', 'black'):
        raise ValueError('Expected a private player perspective')
    plies = private['decisions'] if plies is None else plies
    facts = []
    for ply in plies:
        counts = private['captured_counts'][ply]
        if counts.shape != (7,) or not np.issubdtype(counts.dtype, np.integer) or (counts < 0).any():
            raise ValueError('Expected seven nonnegative captured-piece counts')
        total = int(private['enemy_totals'][ply])
        if int(counts.sum()) + total != 16 or counts[6]:
            raise ValueError('Capture inventory requires a nonterminal endpoint')
        captures = []
        for category, count in enumerate(counts):
            piece, color = (('p', 0), ('n', 0), ('b', 0), ('b', 1), ('r', 0), ('q', 0), ('k', 0))[category]
            captures.extend([(piece, color)] * int(count))
        facts.append(InventoryFacts(side == 'white', int(ply), total, tuple(captures)))
    return facts


def export_private(replay, side, *, stop_ply=None):
    if side not in ('white', 'black'):
        raise ValueError('Expected player perspective')
    stream = HistoryInventory(side == 'white')
    features, totals, captures, decisions = [], [], [], []
    for ply, frame in enumerate(replay['frames'][:-1]):
        if stop_ply is not None and ply > stop_ply:
            break
        event = stream.observe(frame[side])
        facts = stream.facts()
        features.append(event.features)
        totals.append(facts.enemy_total)
        captures.append(capture_counts(facts.captures))
        if event.own_turn:
            decisions.append(ply)
        if stop_ply == ply:
            break
        if event.own_turn:
            stream.record_move(replay['frames'][ply + 1]['move'])
    return dict(features=np.asarray(features, dtype=np.bool_),
                enemy_totals=np.asarray(totals, dtype=np.int64),
                captured_counts=np.asarray(captures, dtype=np.int64).reshape(-1, 7),
                decisions=np.asarray(decisions, dtype=np.int64))


def make_masks(private, targets, side):
    if not len(targets):
        empty = np.zeros((0, 64, 7), dtype=np.bool_)
        return empty, empty.copy()
    f = torch.tensor(private['features'][private['decisions']], dtype=torch.float32)
    labels = torch.from_numpy(targets)
    parent = Constraints.from_private(f, private['enemy_totals'][private['decisions']])
    masks = parent.masks(labels).numpy()
    inventory = InventoryConstraints(f, facts_from_private(private, side))
    inventory_masks = inventory.masks(labels).numpy()
    assert not (inventory_masks & ~masks).any()
    return masks, inventory_masks


def audit_export(replay, side):
    # Parent independently validates rules, observations and private feature
    # parity. Our representation is fixed before either target construction.
    private = export_private(replay, side)
    parent, targets, audit = audit_parent(replay, side)
    assert all(np.array_equal(private[k], parent[k]) for k in parent)
    assert np.array_equal(targets, targets_after_export(replay, side, private))
    redacted = deepcopy(replay)
    for key in ('result', 'reason', 'id', 'whitePlayerId', 'blackPlayerId'):
        redacted[key] = 'hidden'
    for ply, frame in enumerate(redacted['frames']):
        frame['board'] = '!'
        frame['black' if side == 'white' else 'white'] = '!'
        frame['clocks'] = [-1, -1]
        if ply and (((ply - 1) % 2 == 0) != (side == 'white')):
            frame['move'] = 'hidden'
    masked_private = export_private(redacted, side)
    assert all(np.array_equal(private[k], masked_private[k]) for k in private)
    if len(targets):
        for ply in sorted(set(private['decisions'][[0, len(targets)//2, -1]].tolist())):
            prefix = export_private(redacted, side, stop_ply=ply)
            for key in private:
                expected = private[key][private[key] <= ply] if key == 'decisions' else private[key][:ply+1]
                assert np.array_equal(prefix[key], expected), key
    independent = captures_before(redacted, side)
    for index, ply in enumerate(private['decisions']):
        assert np.array_equal(private['captured_counts'][ply], capture_counts(independent[int(ply)]))
        # Referee supervision is audited only after the private inputs exist.
        assert possible(targets[index], independent[int(ply)], side, int(ply))
    masks, inventory_masks = make_masks(private, targets, side)
    stream = dict(**private, targets=targets, masks=masks, inventory_masks=inventory_masks)
    report = dict(**audit, typedCaptureRedactionPassed=True, typedCapturePrefixPassed=True,
                  independentCaptureLedgerPassed=True, allActualTargetsAdmitted=True,
                  maskedChoicesRemoved=int((masks & ~inventory_masks).sum()))
    return stream, report
