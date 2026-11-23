"""Exact opponent interfaces and full-cohort accounting; no bot execution."""
from pathlib import Path


KINDS = {'bounded-misty', 'native-adaptive', 'native-auxiliary'}
OPPONENTS = ('adaptive', 'auxiliary', 'misty-opening', 'misty-resolve', 'misty-idle')
FAILURES = ('candidateForfeits', 'opponentForfeits', 'clockAnomalies',
            'protocolErrors', 'overshoots', 'memoryViolations', 'missingMetrics',
            'startupAuditFailures')


def command_for(root, spec, manifest, seed, metrics):
    """Preserve the exact frozen flag list; never infer a native variant."""
    if spec['kind'] not in KINDS:
        raise ValueError('Unknown frozen bot kind')
    if spec['kind'] == 'bounded-misty':
        return [manifest['python'], str(Path(root)/spec['adapter']), *spec['flags'],
                '--seed', str(seed), '--stockfish', manifest['stockfish'],
                '--metrics', str(metrics)]
    return [str(Path(root)/spec['binary']), *spec['flags'], '--seed', str(seed),
            '--metrics', str(metrics)]


def schedule(plan, stage):
    count = plan[stage]['gamesPerOpponent']
    assert isinstance(count, int) and count > 0 and count % 2 == 0
    names = list(plan['opponents'])
    assert set(names) == set(OPPONENTS) and len(names) == len(OPPONENTS)
    games = []
    for pair in range(count//2):
        for name in names[pair % len(names):] + names[:pair % len(names)]:
            seed = plan['opponents'][name][stage+'SeedStart'] + pair
            games.extend((name, seed, color) for color in ('black', 'white'))
    assert len(games) == len(set(games))
    assert len({seed for _, seed, _ in games}) == len(games)//2
    return games


def summarize(games, audits, attempts, expected_keys):
    from benchmarks.misty_v1_opponents.study import summarize as prior_summary
    expected = set(expected_keys)
    assert len(expected) == len(expected_keys) and len({k[0] for k in expected}) == 1
    keys = [(g['opponent'], g['seed'], g['color']) for g in games]
    if len(set(keys)) != len(keys) or not set(keys) <= expected:
        raise ValueError('Duplicate or unregistered game')
    for g in games:
        if g['result'] not in ('1-0', '0-1', '1/2-1/2', '*'):
            raise ValueError('Unknown result')
        actual = (None if g['result'] == '*' else .5 if g['result'] == '1/2-1/2'
                  else float(g['result'] == ('1-0' if g['color'] == 'white' else '0-1')))
        if g['score'] != actual:
            raise ValueError('Score disagrees with result/color')
    total = prior_summary(games, audits, attempts, len(expected))
    total.pop('favorableForProvisionalV1')
    total['partial'] = set(keys) != expected
    total['cleanAudits'] = total['cleanAudits'] and all(
        not any(a.get(k) for k in FAILURES) for a in audits)
    total['goalScoreReached'] = bool(len(expected) == 24 and not total['partial']
        and total['cleanAudits'] and total['points'] >= 18)
    total['confirmationPassed'] = False
    total['promotion'] = False
    return total


def all_opponents_pass(totals):
    if set(totals) != set(OPPONENTS):
        return False
    return all(t['expectedGames'] == t['games'] == 24 and not t['partial']
               and t['cleanAudits'] and t['points'] >= 18 and t['goalScoreReached']
               for t in totals.values())
