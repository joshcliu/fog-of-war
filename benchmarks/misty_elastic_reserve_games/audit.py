"""Reserve-specific evidence checks; no engine execution or gate relaxation."""
import math


CANCELLATIONS = (
    'whole-turn ', 'commit guard deadline', 'bounded tree capacity',
    'Stockfish turn deadline; stop requested',
    'Stockfish drain deferred to next turn', 'Stockfish response deadline',
)
PHASES = ('wire-safety-short', 'wire-safety-normal', 'parent-screen')


def schedule(plan, phase):
    """One fixed sequence, with both colors and alternating first color."""
    assert phase in PHASES
    spec = next(s for s in plan['stages'] if s['name'] == phase)
    count = spec['games']
    assert count == (24 if phase == 'parent-screen' else 4)
    result = []
    for pair in range(count//2):
        colors = ('white', 'black') if pair % 2 == 0 else ('black', 'white')
        result.extend((spec['seedStart']+pair, color) for color in colors)
    assert len(result) == len(set(result)) == count
    return result


def audit_reserve(row, candidate):
    """Validate actual telemetry against the appropriate reserve, unmodified."""
    reserve = .35 if candidate else 1.
    idle = row['idleBeliefBudget']
    assert idle['searchReserveSeconds'] == reserve
    if candidate:
        assert row['elasticReserve'] == dict(
            enabled=True, searchReserveSeconds=.35, totalTurnBudgetUnchanged=True)
    else:
        assert 'elasticReserve' not in row
    assert row['catastropheShortcircuit']['enabled']
    assert type(idle['extraSlices']) is int and idle['extraSlices'] >= 0
    assert type(idle['initialWorlds']) is int and idle['initialWorlds'] >= 0
    assert type(idle['initialComplete']) is bool
    assert math.isfinite(idle['extraSeconds']) and idle['extraSeconds'] >= 0
    assert idle['finalWorlds'] == row['currentWorlds']
    assert idle['finalComplete'] == row['enumerationComplete']
    assert idle['recovered'] == (idle['initialWorlds'] == 0 and row['currentWorlds'] > 0)
    assert math.isfinite(row['beliefSeconds']) and row['beliefSeconds'] >= 0
    commit_reserve = min(.15, .10*row['budgetSeconds'])
    if idle['extraSlices']:
        assert idle['initialWorlds'] == 0 and not idle['initialComplete']
        assert row['beliefSeconds'] <= row['budgetSeconds']-commit_reserve-reserve+.1
        assert idle['extraSeconds'] <= row['beliefSeconds']+.002
    else:
        assert idle['extraSeconds'] == 0 and not idle['recovered']
        assert row['beliefSeconds'] <= min(1., .30*row['budgetSeconds'])+.1
    assert row['snapshot']['size'] == row['currentWorlds']
    assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
    assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32
    assert 0 <= row['currentWorlds'] <= 262144
    if row['error']:
        assert row['searchInterrupted'] and row['error'].startswith(CANCELLATIONS)
    assert row['source'] in ('book', 'search', 'search_checkpoint', 'emergency')
    # Complete-policy and clock contracts are separately checked on the real
    # wire stream; ordinary cancellations remain recorded, never discarded.
    used_band = bool(candidate and idle['extraSlices'] and
        row['beliefSeconds'] > row['budgetSeconds']-commit_reserve-1.+.1)
    return dict(decisions=1, emergencies=int(row['source']=='emergency'),
        extensions=int(idle['extraSlices']>0), recoveries=int(idle['recovered']),
        cancellations=int(bool(row['error'])), usedExtraBand=int(used_band),
        searchedAfterExtraBand=int(used_band and row['source'] in ('search', 'search_checkpoint')))
