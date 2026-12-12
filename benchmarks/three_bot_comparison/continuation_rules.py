"""October 30 amendment: score attributed bot failures; preserve experiment integrity."""
from collections import Counter

from referee import failure_code
from three_bot_comparison.report import summarize

BOT_FAILURES = {'time_limit', 'exited', 'illegal_move', 'malformed_move',
                'early_move', 'initialization_timeout', 'output_limit',
                'invalid_output', 'input_not_read'}


def inclusive_outcome(replay):
    result = replay.get('result')
    if result not in ('1-0', '0-1', '1/2-1/2'):
        return 'infrastructure-error'
    side = replay.get('failedSide')
    reports = replay.get('studentReports', [])
    if side is None:
        return 'normal' if not reports else 'review-required'
    if side not in ('white', 'black') or result != ('0-1' if side == 'white' else '1-0'):
        return 'review-required'
    if len(reports) != 1:
        return 'review-required'
    report = reports[0]
    code, phase = report.get('code'), report.get('phase')
    if report.get('side') != side or code not in BOT_FAILURES:
        return 'review-required'
    if phase not in ('initialization', 'observation', 'move'):
        return 'review-required'
    if code == 'time_limit' and phase != 'move':
        return 'review-required'
    reason = replay.get('reason', '').removeprefix('Bot startup failed: ')
    if failure_code(reason) != code:
        return 'review-required'
    return 'scored-bot-forfeit'


def identity(game):
    return game['pairing'], game['seed'], game['color']


def remaining_jobs(plan, schedule, completed):
    keys = [identity(g) for g in completed]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate completed game; refusing to double count')
    jobs = list(schedule(plan, 'screen'))
    intended = {(p['id'], seed, color) for p, seed, color in jobs}
    if not set(keys) <= intended:
        raise ValueError('Imported game outside registered schedule')
    return [(p, seed, color) for p, seed, color in jobs
            if (p['id'], seed, color) not in set(keys)]


def inclusive_summary(games, expected=24):
    report = summarize(games, expected)
    report['failureTypes'] = dict(Counter(g.get('failureCode') or 'unspecified'
                                         for g in games if g['failure']))
    clean = [g for g in games if not g['failure'] and g['score'] is not None]
    report['nonForfeitDiagnostic'] = dict(games=len(clean), points=sum(g['score'] for g in clean),
        caveat='Conditional on both bots finishing; not the primary performance score.')
    report['primaryScoreIncludesAllForfeits'] = True
    return report
