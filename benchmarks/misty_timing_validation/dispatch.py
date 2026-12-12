"""Fail-closed binding of a completed timing screen to one fresh opponent cohort."""
from benchmarks.misty_time_allocation.study import schedule as source_schedule, total
from benchmarks.misty_timing_validation.audit import timing_profile
from benchmarks.misty_validation.contracts import OPPONENTS, command_for, schedule

STAGES = ('safety-short', 'safety-normal', 'screen')
LIMITS = {
    'safety-short': dict(base=30, increment=1, maxPlies=80, maxGameSeconds=300, gamesPerOpponent=2),
    'safety-normal': dict(base=180, increment=2, maxPlies=60, maxGameSeconds=600, gamesPerOpponent=2),
    'screen': dict(base=180, increment=2, maxPlies=1000, maxGameSeconds=3000, gamesPerOpponent=24),
}


def select_completed(source, progress, summaries):
    """Recompute the registered selection from the ENTIRE completed source cohort.

    This accounting gate is additional to the independent replay/provenance
    review and remote process-absence check. It is not itself a replay audit.
    """
    assert progress['status'].startswith('complete;')
    assert progress['activeGame'] is None and progress['pendingGame'] is None
    assert set(summaries) == set(source['stageOrder']) == set(STAGES)
    expected = [(stage, *key) for stage in source['stageOrder'] for key in source_schedule(source, stage)]
    attempts = progress['attempts']
    assert len(expected) == len(attempts) == 96
    assert [tuple(a[k] for k in ('stage', 'arm', 'seed', 'color')) for a in attempts] == expected
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
    assert len(progress['diagnosticAttempts']) == len(source['diagnostics']) == 21
    assert [a['id'] for a in progress['diagnosticAttempts']] == [a['id'] for a in source['diagnostics']]
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in progress['diagnosticAttempts'])
    totals = {}
    for stage in source['stageOrder']:
        saved = summaries[stage]
        assert set(saved['games']) == set(saved['audits']) == set(saved['results']) == set(source['arms'])
        for arm in source['arms']:
            entries = [a for a in attempts if a['stage'] == stage and a['arm'] == arm]
            value = total(source, stage, arm, saved['games'][arm], saved['audits'][arm], entries)
            assert not value['partial'] and value['cleanAudits']
            for field in ('games', 'expectedGames', 'points', 'wins', 'draws', 'losses', 'failures',
                          'partial', 'cleanAudits', 'screenPassed'):
                assert saved['results'][arm][field] == progress['stages'][stage+':'+arm][field] == value[field]
            if stage == 'screen': totals[arm] = value
    eligible = [arm for arm in source['selectionOrder'] if totals[arm]['screenPassed']]
    selected = min(eligible, key=lambda arm: (-totals[arm]['points'], source['selectionOrder'].index(arm))) if eligible else None
    assert progress['selectedArm'] == selected
    return selected


def validate_binding(plan, source, roster, selected):
    assert plan['status'] == 'registered' and selected in source['arms']
    assert plan['selectedArm'] == selected
    assert plan['bots']['candidate'] == source['bots'][selected]
    assert timing_profile(plan['bots']['candidate']) == selected
    assert plan['manifest'] == source['manifest']
    assert plan['resources'] == source['resources'] == roster['resources']
    assert plan['hostAdmission'] == source['hostAdmission']
    assert plan['stageOrder'] == list(STAGES)
    assert set(plan['opponents']) == set(OPPONENTS)
    assert set(plan['bots']) == {'candidate', *OPPONENTS}
    for entry in roster['opponents']:
        # Preserve every frozen flag and artifact field, not just a label.
        assert plan['bots'][entry['id']] == entry
    for stage, values in LIMITS.items():
        assert plan[stage] == values
    full = [(stage, *key) for stage in STAGES for key in schedule(plan, stage)]
    assert len(full) == len(set(full)) == 140
    seeds = {seed for _, _, seed, _ in full}
    assert len(seeds) == 70 and all(isinstance(s, int) and s > 0 for s in seeds)
    old = {seed for stage in source['stageOrder'] for _, seed, _ in source_schedule(source, stage)}
    assert not seeds & old
    # Both players' random streams must be fresh/disjoint within this cohort.
    assert not seeds & {seed+1_000_000 for seed in seeds}
    assert not {seed+offset for seed in seeds for offset in (0, 1_000_000)} & {
        seed+offset for seed in old for offset in (0, 1_000_000)}
    assert plan['goalRule'] == dict(pointsPerOpponent=18, gamesPerOpponent=24, allOpponents=True)
    assert plan['confirmation'] is False and plan['promotion'] is False
    return full


def commands_for(root, plan, manifest, opponent, stage, seed, color, paths):
    assert (opponent, seed, color) in schedule(plan, stage), 'Unregistered game'
    assert len(paths) == 2 and paths[0] != paths[1]
    ids = ('candidate', opponent)
    commands = [command_for(root, plan['bots'][name], manifest, seed+i*1_000_000, paths[i])
                for i, name in enumerate(ids)]
    sides = [color, 'white' if color == 'black' else 'black']
    return (commands if color == 'white' else commands[::-1]), dict(zip(sides, [plan['bots'][n] for n in ids]))
