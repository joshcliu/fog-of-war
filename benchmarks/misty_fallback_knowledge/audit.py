"""Replay private emergency choices without hidden-board input."""
from copy import deepcopy
import json

from benchmarks.misty_resilience.match import audit_repairs


def audit_knowledge(row, history, flags, recent=()):
    assert '--private-emergency' in flags and '--king-shield' in flags
    assert '--shadow-belief' not in flags and '--evidence-guard' not in flags
    report = row['privateEmergency']; shield = report['shieldGuard']
    captor_enabled = '--hidden-captor' in flags
    captor = report.get('hiddenCaptor')
    assert shield['enabled'] and bool(captor is not None) == captor_enabled
    legal = {m.uci() for m in history.legal_moves()}
    assert shield['before'] in legal and shield['after'] in legal
    # Validate the completed base scorer before either additional selection.
    base = deepcopy(row)
    if row['source'] == 'emergency': base['move'] = shield['before']
    audit_repairs(base, history, ['--private-emergency'])
    selected = shield['after']
    if captor_enabled:
        assert captor['enabled'] and captor['before'] == selected
        assert captor['after'] in legal
        if not captor['completed']: assert not captor['applied'] and captor['after'] == selected
        selected = captor['after']
    if not shield['completed']: assert not shield['applied'] and shield['after'] == shield['before']
    if row['source'] == 'emergency': assert row['move'] == selected
    # Recompute only completed decisions, with current private history and own
    # previous choices. This audit runs after the timed game, under its lock.
    if report['completed'] and shield['completed'] and (not captor_enabled or captor['completed']):
        if captor_enabled: from benchmarks.misty_hidden_captor.policy import choose
        else: from benchmarks.misty_king_shield.policy import choose
        expected_move, expected = choose(history, history.legal_moves(), recent,
                                         enabled=True, end=1., now=lambda: 0.)
        expected = json.loads(json.dumps(expected))  # Serialized metrics use lists for ranks.
        assert expected['scores'] == report['scores']
        assert expected['shieldGuard'] == shield
        if captor_enabled: assert expected['hiddenCaptor'] == captor
        assert expected_move.uci() == selected
    return dict(emergencyUsed=int(row['source'] == 'emergency'), guardRejections=0,
                shieldOverrides=int(row['source'] == 'emergency' and shield['applied']),
                captorOverrides=int(row['source'] == 'emergency' and captor_enabled and captor['applied']))
