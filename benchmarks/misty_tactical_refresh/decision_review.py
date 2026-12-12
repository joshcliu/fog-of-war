"""Pure saved-decision contract, including explicitly handled controller paths.

This validates telemetry, not playing strength. The private-wire referee remains
responsible for legality and charged clocks. Unknown errors are always rejected.
"""
import math


def decision(row):
    source = row['source']
    assert source in ('search', 'search_checkpoint', 'emergency', 'book')
    assert row['endpoint'] == row['ply'] == row['snapshot']['endpoint']
    assert row['digest'] == row['snapshot']['digest']
    assert math.isfinite(row['decisionSeconds']) and math.isfinite(row['budgetSeconds'])
    assert 0 <= row['decisionSeconds'] <= row['budgetSeconds'] + .1
    assert len(row['roots']) <= 32 and row['treeNodes'] <= 8192
    assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
    error = row['error']
    if error is not None:
        assert error in ('whole-turn search deadline', 'whole-turn commit deadline')
        assert row['searchInterrupted'] and source in ('search_checkpoint', 'emergency')
        if source == 'search_checkpoint':
            assert row['completedPolicyRetained'] and row['retainedCommitUsed']
        else:
            assert not row['retainedCommitUsed']
    if source == 'search_checkpoint':
        assert error is not None and row['completedPolicyRetained'] and row['retainedCommitUsed']
    if source == 'book':
        assert error is None and row['policyAction'].endswith(':pre')
        assert row['iterations'] == 0 and row['treeNodes'] == 0 and not row['roots']
        assert row['kingGuard'] is None and not row['guards']
    if source in ('search', 'search_checkpoint'):
        assert row['iterations'] > 0 and row['currentWorlds'] > 0
        assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
        assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
    return source
