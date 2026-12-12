"""Independent clock arithmetic; original private-decision and idle contracts."""
import math
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.three_bot_comparison.match import audit_completeness
from benchmarks.misty_idle_budget.match import audit_idle


def expected_budget(clock, increment, profile):
    # Deliberately does not call the production budget function.
    old = min(5., .8*increment+max(0., clock-10.)/50.)
    if profile is not None:
        factor = {'conservative': .4, 'moderate': .8, 'aggressive': 1.2}[profile]
        target = min(5*factor, max(increment/2, factor*old))
    else:
        target = old
    return min(max(0., clock-min(.25, clock/10)), target)


def audit(replay, rows_by_side, profiles, spec):
    assert set(rows_by_side) == set(profiles) == {'white', 'black'}
    assert not replay.get('failedSide') and replay['result'] != '*'
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
    frames = replay['frames']
    assert [f['ply'] for f in frames] == list(range(len(frames)))
    assert not audit_completeness(replay, rows_by_side)
    startup = audit_startup(replay)
    wire = {}
    for event in replay['protocol']['events']:
        if event['direction'] != 'input': continue
        text = event['text']
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert text == frames[event['ply']][event['side']]
            continue
        try: value = float(text)
        except ValueError: continue
        assert math.isfinite(value) and value > 0
        key = event['side'], event['ply']
        assert key not in wire
        wire[key] = value
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        actor = ply % 2
        assert min(after['clocks']) > 0
        assert abs(before['clocks'][1-actor]-after['clocks'][1-actor]) < 1e-6
        assert before['clocks'][actor]+spec['increment']-after['clocks'][actor] >= -2e-6
    counts = {}
    for side, rows in rows_by_side.items():
        info = dict(decisions=len(rows), emergencies=0, idleActivations=0, idleRecoveries=0,
                    incompleteOptionalGuards=0, treeCapApproaches=0, seconds=0., allowances=0.)
        plies = list(range(0 if side == 'white' else 1, len(frames)-1, 2))
        assert len(rows) == len(plies)
        for ply, row in zip(plies, rows):
            clock = wire[side, ply]
            before, after = frames[ply], frames[ply+1]
            charged = before['clocks'][ply % 2]+spec['increment']-after['clocks'][ply % 2]
            assert row['move'] == after['move'] and row['decisionSeconds'] <= charged+.002
            assert abs(row['inputClockSeconds']-clock) < 2e-6
            expected = expected_budget(clock, spec['increment'], profiles[side])
            assert abs(row['budgetSeconds']-expected) < 1e-9
            assert 0 <= row['decisionSeconds'] <= expected+.1
            assert 0 < row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= 8192
            assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply'] == ply
            assert row['snapshot']['digest'] == row['digest']
            if profiles[side] is not None:
                timing = row['timingProfile']
                assert timing['name'] == profiles[side] and abs(timing['targetBudgetSeconds']-expected) < 1e-9
                assert abs(timing['originalBudgetSeconds']-expected_budget(clock, spec['increment'], None)) < 1e-9
            else: assert 'timingProfile' not in row
            audit_decision(row, before[side], side)
            activated, recovered = audit_idle(row)
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            info['emergencies'] += int(row['source'] == 'emergency')
            info['idleActivations'] += activated; info['idleRecoveries'] += recovered
            info['incompleteOptionalGuards'] += int(row['guardIncomplete'])
            info['treeCapApproaches'] += int(row['treeNodes'] >= 7373)
            info['seconds'] += row['decisionSeconds']; info['allowances'] += expected
        counts[side] = info
    return dict(passed=True, startup=startup, sides=counts)
