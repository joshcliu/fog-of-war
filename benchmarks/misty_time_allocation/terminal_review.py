"""Terminal-only timing audit: all diagnostics/games, independent selection, no play."""
import argparse
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_time_allocation.diagnostic_review import review as review_diagnostics
from benchmarks.misty_time_allocation.mechanism_review import review as review_games
from benchmarks.misty_timing_validation.dispatch import select_completed


def read(path): return json.loads(Path(path).read_text())


def require_terminal(snapshot, progress, job_id, protocol):
    jobs = [j for j in snapshot['jobs'] if j['id'] == job_id]
    assert len(jobs) == 1
    job = jobs[0]
    assert job['status'] == 'completed' and job['exitCode'] == 0
    assert job['processPresent'] is False and job['pid'] > 0
    command = job['command']; assert command.count('--plan') == 1
    # The registered remote launcher uses a repository-relative plan path.
    assert command[command.index('--plan')+1] == protocol
    assert datetime.fromisoformat(snapshot['checkedAt']) >= datetime.fromisoformat(progress['checkedAt'])
    assert progress['status'].startswith('complete;')
    assert progress['activeGame'] is None and progress['pendingGame'] is None
    return job


def review(plan):
    source = read(ROOT/plan['cohortProtocol']); root = ROOT/source['output']
    progress = read(ROOT/plan['progressSnapshot'])
    # No old prefix may masquerade as the cohort's current terminal ledger.
    assert progress == read(root/'progress.json') and plan['closedGames'] == 96
    snapshot = read(ROOT/plan['remoteStatus'])
    job = require_terminal(snapshot, progress, plan['job'], plan['cohortProtocol'])
    summaries = {stage:read(root/(stage+'-summary.json')) for stage in source['stageOrder']}
    selected = select_completed(source, progress, summaries)
    diagnostics = review_diagnostics(dict(cohortProtocol=plan['cohortProtocol'],
                                          diagnosticProgressSnapshot=plan['progressSnapshot']))
    games = review_games(plan)
    assert diagnostics['passed'] and diagnostics['processes'] == 21
    assert games['passed'] and games['games'] == 96
    # Check accounting against every individual audited game, not just sums.
    by_key = {(g['stage'], g['arm'], g['seed'], g['color']):g for g in games['gamesReviewed']}
    assert len(by_key) == 96
    for stage, summary in summaries.items():
        for arm, entries in summary['games'].items():
            for entry in entries:
                actual = by_key[stage, arm, entry['seed'], entry['color']]
                for key in ('score', 'reason', 'plies'): assert entry[key] == actual[key]
    admission_seconds = 0.
    for path in sorted((root/'host-admission').glob('*.jsonl')):
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        assert rows; admission_seconds += rows[-1]['elapsedSeconds']
    assert len(list((root/'host-admission').glob('*.jsonl'))) == 97
    assert admission_seconds <= progress['admissionSecondsCharged'] <= source['hostAdmission']['maximumTotalWaitSeconds']
    return dict(passed=True, terminalVerified=True, selectedArm=selected, games=96,
        decisions=games['decisions'], diagnosticProcesses=21,
        sourceProtocolSha256=sha(ROOT/plan['cohortProtocol']), progressSha256=sha(root/'progress.json'),
        remoteStatusSha256=sha(ROOT/plan['remoteStatus']), job=plan['job'], pid=job['pid'],
        workerAbsentAt=snapshot['checkedAt'], sourcePins=games['sourcePins'],
        totals={stage:summaries[stage]['results'] for stage in source['stageOrder']},
        diagnostics=diagnostics, allocationGroups=games['groups'], gamesReviewed=games['gamesReviewed'],
        admissionSeconds=admission_seconds, newGames=0, goalComplete=False, confirmationPassed=False,
        promotion=False, defaultChanged=False,
        limitations='Complete Linux screen audit, not independent confirmation or multi-opponent validation. '
                    'Remote worker verified Linux runtime hashes; unavailable Linux binaries are not rehashed on this Mac.')


def contracts(plan):
    """Exercise terminal identity checks on genuine closed and live workers."""
    from benchmarks.misty_validation.harness import rejected
    old = plan['completedFixture']
    snapshot, progress = read(ROOT/old['snapshot']), read(ROOT/old['progress'])
    require_terminal(snapshot, progress, old['job'], old['protocol'])
    current = plan['liveFixture']
    rejected(lambda:require_terminal(read(ROOT/current['snapshot']), read(ROOT/current['progress']),
                                     current['job'], current['protocol']))
    for damage in ('present', 'exit', 'stale', 'partial', 'active', 'pending', 'duplicate', 'command'):
        s, p = deepcopy(snapshot), deepcopy(progress)
        j = next(j for j in s['jobs'] if j['id'] == old['job'])
        if damage == 'present': j['processPresent'] = True
        elif damage == 'exit': j['exitCode'] = 1
        elif damage == 'stale': s['checkedAt'] = '2000-01-01T00:00:00+00:00'
        elif damage == 'partial': p['status'] = 'screen'
        elif damage == 'active': p['activeGame'] = {'status':'running'}
        elif damage == 'pending': p['pendingGame'] = {'status':'waiting'}
        elif damage == 'duplicate': s['jobs'].append(deepcopy(j))
        else: j['command'][j['command'].index('--plan')+1] = 'different-protocol.json'
        rejected(lambda:require_terminal(s, p, old['job'], old['protocol']))
    return dict(passed=True, closedWorkerAccepted=old['job'], liveWorkerRejected=current['job'],
                corruptionsRejected=8, newGames=0, terminalCohortAudited=False, selectionAuthorized=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--check', action='store_true')
    a = p.parse_args(); plan = read(a.plan)
    if a.check:
        result = contracts(plan) if plan.get('mode') == 'contracts' else review(plan)
        save(ROOT/plan['output']/'audit.json', result)
        print(json.dumps({k:result[k] for k in ('passed', 'games', 'decisions', 'selectedArm', 'terminalCohortAudited') if k in result})); return
    with locked_job(a.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__ == '__main__': main()
