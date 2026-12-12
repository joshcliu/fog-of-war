"""Protocol audit for measured-memory growing search.

All clocks, private observations, decisions and virtual-memory checks unchanged.
The surrounding package/activation audit establishes which arm actually ran.
"""
import math
from benchmarks.misty_v1_opponents.match import audit_completeness, audit_startup, audit_decision

def audit_protocol(replay, rows_by_side, kinds, spec):
    """Both private wire streams, all accepted moves, and both clocks."""
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
    frames = replay['frames']
    assert [f['ply'] for f in frames] == list(range(len(frames)))
    assert not audit_completeness(replay, rows_by_side)
    startup = audit_startup(replay)
    wire = {}
    for e in replay['protocol']['events']:
        if e['direction'] != 'input':
            continue
        text = e['text']
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert text == frames[e['ply']][e['side']]
            continue
        try:
            value = float(text)
        except ValueError:
            continue  # Initialization syntax is checked by audit_startup.
        assert math.isfinite(value) and value > 0
        key = e['side'], e['ply']
        assert key not in wire
        wire[key] = value
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        actor = ply % 2
        assert min(after['clocks']) > 0
        assert abs(before['clocks'][1-actor] - after['clocks'][1-actor]) < 1e-6
        assert before['clocks'][actor] + spec['increment'] - after['clocks'][actor] >= -2e-6
    for side, rows in rows_by_side.items():
        plies = list(range(0 if side == 'white' else 1, len(frames)-1, 2))
        # Extra unfinished metrics on a forfeit remain preserved, never scored
        # as an accepted move. The outer gate still rejects every forfeit.
        for ply, row in zip(plies, rows):
            clock = wire[side, ply]
            before, after = frames[ply], frames[ply+1]
            charged = before['clocks'][ply % 2] + spec['increment'] - after['clocks'][ply % 2]
            assert row['move'] == after['move'] and row['decisionSeconds'] <= charged + .002
            bounded = kinds[side] == 'bounded-misty'
            assert abs(row['inputClockSeconds' if bounded else 'clockAtPrompt'] - clock) < 2e-6
            if bounded:
                budget = min(max(0., clock-min(.25, .1*clock)),
                             min(5., .8*spec['increment']+max(0., clock-10.)/50.))
                assert abs(row['budgetSeconds']-budget) < 1e-9
                assert row['decisionSeconds'] <= budget+.1
                ceiling = (2**63-1 if (row.get('memoryGrowth') or {}).get('enabled') else
                           262144 if (row.get('anytimeSearch') or {}).get('growth') is True else 8192)
                assert row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= ceiling
                assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply'] == ply
                assert row['snapshot']['digest'] == row['digest']
                audit_decision(row, before[side], side)
    return startup

