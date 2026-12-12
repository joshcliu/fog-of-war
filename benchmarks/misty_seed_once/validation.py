"""Bind only a completed repair cohort to the entire frozen opponent roster.

Pure accounting/command contracts. This module never starts games and does not
replace the independent replay, runtime-hash and terminal-process review.
"""
from copy import deepcopy
from pathlib import Path

from benchmarks.misty_validation.contracts import OPPONENTS, schedule
from benchmarks.misty_timing_validation.dispatch import STAGES, LIMITS


def source_schedule(source):
    games = []
    for arm, spec in source['arms'].items():
        for phase, count, start in (
            ('safety-short', 4, spec['safetySeed']),
            ('safety-normal', 4, spec['safetySeed']+2),
            ('screen', 24, spec['screenSeed']),
        ):
            for pair in range(count//2):
                for color in ('white', 'black'):
                    games.append((arm, phase, start+pair, color))
    assert len(games) == len(set(games)) == 64
    assert len({seed for _, _, seed, _ in games}) == 32
    return games


def diagnostic_labels(source):
    names = ['cli-contract', *['build-'+arm for arm in source['arms']], 'startup-wire', 'native-parent']
    for arm in source['arms']:
        names += ['native-'+arm+'-off', 'contracts-'+arm]
    names += ['reach-oracle', 'private-partition']
    for index in range(len(source['cases'])):
        names.append(f'private-{index}-parent')
        for arm in source['arms']:
            names += [f'private-{index}-{arm}-off', f'private-{index}-{arm}-on']
    return names


def select_completed(source, progress, records):
    assert list(source['arms']) == ['seed', 'combined']
    assert progress['status'] == 'completed; no automatic promotion or confirmation'
    assert progress['active'] is None and progress['pending'] is None
    expected = source_schedule(source)
    labels = diagnostic_labels(source) + [f'{a}-{p}-{s}-{c}' for a, p, s, c in expected]
    attempts = progress['attempts']
    assert [a['id'] for a in attempts] == labels
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
    groups = [f'{a}-{p}' for a in source['arms'] for p in ('safety-short', 'safety-normal', 'screen')]
    assert set(records) == set(progress['stages']) == set(groups)
    points = {}
    for arm in source['arms']:
        for phase in ('safety-short', 'safety-normal', 'screen'):
            group = f'{arm}-{phase}'
            rows = records[group]
            wanted = [(s, c) for a, p, s, c in expected if a == arm and p == phase]
            assert [(g['seed'], g['color']) for g in rows] == wanted
            for g in rows:
                assert g['opponent'] == 'parent' and not g['failure']
                assert g['result'] in ('1-0', '0-1', '1/2-1/2')
                score = .5 if g['result'] == '1/2-1/2' else float(
                    g['result'] == ('1-0' if g['color'] == 'white' else '0-1'))
                assert g['score'] == score
            tally = dict(games=len(wanted), expectedGames=len(wanted),
                         points=sum(g['score'] for g in rows),
                         wins=sum(g['score'] == 1 for g in rows),
                         draws=sum(g['score'] == .5 for g in rows),
                         losses=sum(g['score'] == 0 for g in rows), failures=0, partial=False)
            assert progress['stages'][group] == tally
            if phase == 'screen':
                points[arm] = tally['points']
    eligible = [arm for arm in source['arms'] if points[arm] >= 15]
    selected = max(eligible, key=lambda arm: (points[arm], arm == 'combined')) if eligible else None
    assert progress['eligible'] == eligible and progress['selected'] == selected
    return selected


def candidate_spec(source, selected, remote_root, source_path):
    assert selected in source['arms']
    spec = deepcopy(source['candidate'])
    spec['flags'] += ['--seed-once', '--correctness-plan', str(Path(remote_root)/source_path),
                      '--correctness-arm', selected]
    return spec


def validate_binding(plan, source, roster, selected, remote_root):
    assert plan['status'] == 'registered' and selected in source['arms']
    assert plan['selectedArm'] == selected
    assert plan['bots']['candidate'] == candidate_spec(source, selected, remote_root, plan['sourceProtocol'])
    assert plan['candidateManifest'] == str(Path(source['output'])/(selected+'-manifest.json'))
    assert plan['manifest'] == source['manifest']
    assert plan['resources'] == source['resources']
    assert all(plan['resources'][key] == value for key, value in roster['resources'].items())
    assert plan['hostAdmission'] == source['hostAdmission']
    assert plan['stageOrder'] == list(STAGES)
    assert set(plan['opponents']) == set(OPPONENTS)
    assert set(plan['bots']) == {'candidate', *OPPONENTS}
    for spec in roster['opponents']:
        assert plan['bots'][spec['id']] == spec
    for stage, spec in LIMITS.items():
        assert plan[stage] == spec
    full = [(stage, *game) for stage in STAGES for game in schedule(plan, stage)]
    assert len(full) == len(set(full)) == 140
    seeds = {seed for _, _, seed, _ in full}
    assert len(seeds) == 70 and all(type(seed) is int and seed > 0 for seed in seeds)
    old = {seed for _, _, seed, _ in source_schedule(source)}
    old.update(range(source['startupSeed'], source['startupSeed']+8))
    old.update(source['privateSeed']+i for i in range(len(source['cases'])))
    for key in ('nativeSeed', 'contractSeed', 'oracleSeed', 'partitionSeed'):
        old.update(range(source[key], source[key]+40))
    assert not seeds & {seed+1000000 for seed in seeds}
    assert not {seed+delta for seed in seeds for delta in (0, 1000000)} & {
        seed+delta for seed in old for delta in (0, 1000000)}
    assert plan['goalRule'] == dict(pointsPerOpponent=18, gamesPerOpponent=24, allOpponents=True)
    assert plan['confirmation'] is False and plan['promotion'] is False
    return full
