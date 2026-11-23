"""Review a pre-game host stop, then finish only an immutable cohort suffix.

The original evidence and match plans are read-only. Preflight and games are
separate jobs. No failed game, incomplete attempt, changed bot, new seed, or
relaxed admission threshold can enter this continuation.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def key(game):
    return game['arm'], game['seed'], game['color']


def label(game):
    return f"{game['arm']}-screen-{game['seed']}-{game['color']}"


def suffix(original, progress, state):
    """Reject any condition other than a clean prefix and pre-game host stop."""
    assert state['status'] == 'failed' and state['exitCode'] != 0
    assert progress['status'] == 'failed; preserve every attempt'
    assert progress['error'] == "HostNotReady('Bounded host-readiness wait expired; no next game launched')"
    assert progress['active'] is None
    completed, attempts = progress['games'], progress['attempts']
    schedule = original['games']; n = len(completed)
    assert 0 < n < len(schedule)
    assert len(attempts) == n and len({key(g) for g in schedule}) == len(schedule)
    assert [key(g) for g in completed] == [key(g) for g in schedule[:n]]
    assert [key(g) for g in attempts] == [key(g) for g in completed]
    for game, attempt in zip(completed, attempts, strict=True):
        assert attempt['label'] == label(game)
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert game['failure'] is None and game['score'] in (0, .5, 1)
    assert progress['pending'] == label(schedule[n])
    return deepcopy(schedule[n:])


def contracts():
    schedule = [dict(arm='a', seed=s, color=c) for s in (1, 2) for c in ('white', 'black')]
    original = dict(games=schedule)
    games = [dict(g, failure=None, score=1) for g in schedule[:2]]
    progress = dict(status='failed; preserve every attempt', active=None,
        error="HostNotReady('Bounded host-readiness wait expired; no next game launched')",
        pending=label(schedule[2]), games=games,
        attempts=[dict(g, label=label(g), status='completed', returncode=0) for g in games])
    state = dict(status='failed', exitCode=1)
    assert suffix(original, progress, state) == schedule[2:]
    cases = []
    for field, value in [('active', 'live'), ('pending', label(schedule[3])),
                         ('error', 'other failure'), ('status', 'running')]:
        bad = deepcopy(progress); bad[field] = value; cases.append((original, bad, state))
    for field, value in [('status', 'running'), ('returncode', 1), ('seed', 8)]:
        bad = deepcopy(progress); bad['attempts'][0][field] = value; cases.append((original, bad, state))
    for field, value in [('failure', 'process exited'), ('seed', 2)]:
        bad = deepcopy(progress); bad['games'][0][field] = value; cases.append((original, bad, state))
    bad = deepcopy(progress); bad['attempts'].append(dict(schedule[2], status='running'))
    cases.append((original, bad, state))
    bad = deepcopy(original); bad['games'][3] = bad['games'][2]
    cases.append((bad, progress, state))
    cases.append((original, progress, dict(status='running', exitCode=None)))
    for args in cases:
        try:
            suffix(*args)
        except (AssertionError, KeyError):
            pass
        else:
            raise AssertionError('Unsafe continuation accepted')
    return dict(passed=True, rejectedCases=len(cases), botCalls=0)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('preflight', 'games'), required=True)
    args = p.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.host_admission import HostAdmission
    from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
    from benchmarks.misty_issue_combination.closed_review import review
    from benchmarks.misty_issue_combination.cohort_selection import ARMS, select
    from benchmarks.misty_validation.contracts import summarize

    with compute_slot(plan['id'] + '-' + args.stage) as fd:
        original = read(ROOT / plan['originalPlan'])
        previous = ROOT / original['output']
        old = read(previous / 'progress.json')
        state = read(ROOT / 'results/remote-jobs' / original['id'] / 'state.json')
        remaining = suffix(original, old, state)
        assert remaining == plan['games'] and len(old['games']) == plan['inheritedGames']
        assert plan['hostAdmission'] == original['hostAdmission']
        assert plan['resources'] == original['resources']
        assert not plan['automaticConfirmation'] and not plan['automaticPromotion']
        out = ROOT / plan['output' if args.stage == 'games' else 'preflightOutput']
        out.mkdir(parents=True, exist_ok=False)
        save(out / 'protocol.json', plan)
        def verify():
            pins = dict(original['hashes'])
            for path in original['artifactManifests']:
                for name, value in read(ROOT / path)['hashes'].items():
                    assert name not in pins or pins[name] == value
                    pins[name] = value
            for group in (read(previous / 'frozen-manifest.json')['generatedHashes'],
                          plan['hashes'], plan['serverOnlyHashes']):
                for name, value in group.items():
                    assert name not in pins or pins[name] == value
                    pins[name] = value
            observed = {name: digest(ROOT / name) for name in pins}
            assert pins == observed, 'Pinned evidence/source/artifact changed'
            return dict(hashes=observed, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'verified-inputs-before.json', verify())
        save(out / 'hardware.json', hardware_gate())
        if args.stage == 'preflight':
            save(out / 'continuation-contracts.json', contracts())
            audit = review(original); save(out / 'inherited-review.json', audit)
            assert audit['passed'] and audit['closedGames'] == plan['inheritedGames']
            # Independent per-game reader verified all decisions, clocks,
            # launch receipts, zero forfeits and unchanged experimental flags.
            save(out / 'verified-inputs-after.json', verify())
            save(out / 'gate.json', dict(passed=True, inheritedGames=audit['closedGames'],
                newGames=0, remainingGames=len(remaining), planSha256=digest(args.plan),
                inheritedReviewSha256=digest(out / 'inherited-review.json'),
                onlyPreGameHostStop=True, thresholdsChanged=False, sourceChanged=False))
            return

        preflight = ROOT / plan['preflightOutput']; gate = read(preflight / 'gate.json')
        assert gate['passed'] and gate['planSha256'] == digest(args.plan)
        assert gate['inheritedReviewSha256'] == digest(preflight / 'inherited-review.json')
        assert gate['inheritedGames'] == plan['inheritedGames'] and gate['newGames'] == 0
        progress = dict(status='starting', attempts=[], games=[], stages={}, partial=True,
            inheritedGames=plan['inheritedGames'], selected=None, defaultChanged=False)
        def record(**kw):
            progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out / 'progress.json', progress)
        record()
        all_games = {arm: [g for g in old['games'] if g['arm'] == arm] for arm in ARMS}
        all_attempts = {arm: [a for a in old['attempts'] if a['arm'] == arm] for arm in ARMS}
        all_audits = {arm: [read(previous / label(g) / 'game/audit.json') for g in all_games[arm]] for arm in ARMS}
        added = {arm: [] for arm in ARMS}; added_audits = {arm: [] for arm in ARMS}
        added_attempts = {arm: [] for arm in ARMS}
        def totals(games, audits, attempts, schedule):
            result = {}
            for arm in ARMS:
                expected = [('parent', g['seed'], g['color']) for g in schedule if g['arm'] == arm]
                row = summarize(games[arm], audits[arm], attempts[arm], expected)
                row.pop('goalScoreReached')
                row.update(candidateForfeits=sum(a['candidateForfeits'] for a in audits[arm]),
                    opponentForfeits=sum(a['opponentForfeits'] for a in audits[arm]))
                row['screenPassed'] = bool(row['games'] == row['expectedGames'] == 24
                    and not row['partial'] and row['cleanAudits'] and row['points'] >= 15
                    and not row['candidateForfeits'] and not row['opponentForfeits'])
                result[arm] = row
            return result
        def score():
            combined = totals(all_games, all_audits, all_attempts, original['games'])
            segment = totals(added, added_audits, added_attempts, remaining)
            save(out / 'screen-summary.json', dict(results=combined, games=all_games,
                audits=all_audits, inheritedOutput=original['output']))
            record(stages={'screen:' + a: row for a, row in segment.items()}, combinedResults=combined)
            return combined
        try:
            deadline = datetime.fromisoformat(plan['originalDeadlineUtc']).timestamp()
            assert deadline > time.time(), 'Original cohort wall deadline expired'
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out / 'host-admission')
            admission.waited = plan['previousAdmissionSecondsCharged']
            python = Path(read(ROOT / original['manifest'])['python'])
            score()
            for spec in remaining:
                arm = spec['arm']; name = label(spec)
                assert not (previous / name).exists(), 'An original pending attempt exists'
                verify(); record(status='waiting for host readiness', pending=name, active=None)
                assert time.time() + plan['hostAdmission']['maximumWaitPerGateSeconds'] < deadline
                admission.wait(name)
                attempt = dict(spec, label=name, status='running')
                added_attempts[arm].append(attempt); all_attempts[arm].append(attempt)
                progress['attempts'].append(attempt)
                record(status='running', pending=None, active=name)
                folder = out / name / 'game'
                try:
                    execution = run_logged([python, ROOT / 'benchmarks/misty_thp/launch.py', '--mode', 'off', '--',
                        python, ROOT / original['candidates'][arm]['matchRunner'], '--plan', previous / (arm + '-matches.json'),
                        '--opponent', 'parent', '--stage', 'screen', '--seed', spec['seed'],
                        '--color', spec['color'], '--output', folder], out / name, 0,
                        timeout=min(original['screen']['maxGameSeconds'], deadline - time.time()), slot_fd=fd)
                    attempt.update(**execution, status='completed' if execution['returncode'] == 0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed', error=repr(error)); raise
                finally:
                    record(active=None)
                verify()
                if (folder / 'summary.json').exists():
                    game = read(folder / 'summary.json')['games'][0]
                    game = {k: v for k, v in game.items() if k != 'metrics'}
                    added[arm].append(game); all_games[arm].append(game)
                    progress['games'].append(dict(arm=arm, stage='screen', **game))
                    if (folder / 'audit.json').exists():
                        audit = read(folder / 'audit.json')
                        added_audits[arm].append(audit); all_audits[arm].append(audit)
                    score()
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6 * 1024**3
                assert len(added[arm]) == len(added_audits[arm]) == len(added_attempts[arm])
                audit = added_audits[arm][-1]
                assert audit['passed'] and game['failure'] is None
                assert audit['candidateForfeits'] == audit['opponentForfeits'] == 0
                if arm == 'a': assert audit['controlledGrowth']['exactConfiguration']
                else: assert audit['tacticalRefresh']['allTransactionChecksPassed']
            segment_review = review(plan); save(out / 'segment-review.json', segment_review)
            assert segment_review['passed'] and segment_review['closedGames'] == len(remaining)
            save(out / 'verified-inputs-after.json', verify())
            combined = score(); selection = select(combined, original['selectionTieOrder'])
            save(out / 'gate.json', dict(integrityPassed=True, results=combined, **selection,
                inheritedGames=len(old['games']), newGames=len(progress['games']),
                infrastructureStopsPreserved=1, resumedWithoutBotOrClockChanges=True))
            record(status='completed; no promotion', partial=False, selected=selection['selected'])
        except BaseException as error:
            record(status='failed; preserve every attempt', error=repr(error), active=None)
            raise


if __name__ == '__main__':
    main()
