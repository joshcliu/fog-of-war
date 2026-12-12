"""Conditional wire safety and unchanged-candidate parent screen on Sketch5.

No caller can dispatch the design file. A separate registered protocol must
bind the completed diagnostic, its independent audit and every source hash.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.misty_elastic_reserve_games.audit import PHASES, audit_reserve, schedule


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prerequisites(plan):
    assert plan['status'] == 'registered' and plan['dispatchAllowed']
    required = (plan['diagnosticProtocol'], plan['diagnosticReview'], plan['runtime'],
        'benchmarks/misty_elastic_reserve_games/study.py',
        'benchmarks/misty_elastic_reserve_games/match.py',
        'benchmarks/misty_elastic_reserve_games/audit.py',
        'benchmarks/misty_elastic_reserve_games/adapter.py')
    assert all(name in plan['expectedFilesSha256'] for name in required)
    for name, digest in plan['expectedFilesSha256'].items():
        assert sha(ROOT/name) == digest, name
    diagnostic = read(ROOT/plan['diagnosticProtocol'])
    assert sha(ROOT/plan['diagnosticProtocol']) == plan['diagnosticProtocolSha256']
    base = ROOT/diagnostic['output']
    assert read(base/'protocol.json') == diagnostic
    progress = read(base/'progress.json'); gate = read(base/'gate.json')
    review = read(ROOT/plan['diagnosticReview'])
    assert progress['status'] == 'completed; diagnostic only'
    assert gate['passed'] and gate['mechanismGatePassed']
    assert review['passed'] and review['mechanismGatePassed']
    assert review['processes'] == 30 and len(review['cases']) == gate['cases'] == 12
    assert review['rescues'] == gate['rescues'] and review['regressions'] == gate['regressions']
    assert review['emergencies'] == gate['emergencies']
    assert len(gate['rescues']) >= 4 and len({r['case'] for r in gate['rescues']}) >= 2
    assert gate['emergencies']['candidate'] <= gate['emergencies']['parent']
    for name, digest in diagnostic['hashes'].items():
        assert sha(ROOT/name) == digest, name
    for name in (diagnostic['manifest'], diagnostic['candidateManifest']):
        manifest = read(ROOT/name)
        pins = manifest.get('hashes', manifest.get('expectedFilesSha256', {}))
        assert pins
        for file, digest in pins.items():
            assert sha(ROOT/file) == digest, file
    assert plan['manifest'] == diagnostic['manifest']
    for role in ('candidate', 'parent'):
        spec = plan[role]
        assert spec['kind'] == 'bounded-misty'
        assert spec['runtimeBuild'] == diagnostic['candidateBuild']
        assert spec['adapter'] == 'benchmarks/misty_elastic_reserve_games/adapter.py'
        expected = ['--elastic-reserve'] if role == 'candidate' else []
        expected += ['--correctness-plan', plan['runtime'], '--correctness-arm', 'combined']
        expected += diagnostic['baseFlags']
        assert spec['flags'] == expected
    assert read(ROOT/plan['runtime']) == dict(arms=dict(combined=dict(
        build=diagnostic['candidateBuild'], combined=True)))
    assert [s['name'] for s in plan['stages']] == list(PHASES)
    for phase, clock in zip(PHASES, ((30, .3, 600), (180, 2, 1000), (180, 2, 1000))):
        s = next(s for s in plan['stages'] if s['name'] == phase)
        assert (s['base'], s['increment'], s['maxPlies']) == clock
        schedule(plan, phase)
    seeds = [seed for phase in PHASES for seed, _ in schedule(plan, phase)]
    assert all(count == 2 for count in Counter(seeds).values())
    return dict(passed=True, diagnostic=diagnostic['id'],
        diagnosticReviewSha256=sha(ROOT/plan['diagnosticReview']),
        candidatePlayingCodeUnchanged=True, sourcePins=len(plan['expectedFilesSha256']))


def contracts(plan, out):
    """Run on Sketch5 under the study's compute lock, before any game."""
    from types import SimpleNamespace
    from unittest.mock import patch
    from benchmarks.misty_elastic_reserve_games import adapter as evidence_adapter
    from benchmarks.misty_elastic_reserve_games.adapter import with_native_counter
    token = object(); returned = {'move': 'a2a3'}; calls = []
    controller = SimpleNamespace(strategy=SimpleNamespace(_engine=SimpleNamespace(
        _stockfish=SimpleNamespace(fallback_count=7))))
    def original(self, *args, **kwargs):
        assert self is controller
        calls.append((args, kwargs))
        return token, returned
    wrapped = with_native_counter(original)
    move, row = wrapped(controller, 'private', 180, fixed_iterations=64)
    assert move is token and row is returned
    assert calls == [(('private',180), {'fixed_iterations':64})]
    assert row == dict(move='a2a3', nativeAudit=dict(stockfishFallbacks=7))
    assert controller.strategy._engine._stockfish.fallback_count == 7
    from benchmarks.misty_catastrophe_shortcircuit import policy as parent_policy
    from benchmarks.misty_elastic_reserve import adapter as feature_adapter
    original_class = parent_policy.Controller; original_play = original_class.play
    class ReboundController(original_class):
        def play(self, *args, **kwargs):
            return 'fixture only'
    rebound_play = ReboundController.play
    def rebind():
        assert original_class.play is not original_play
        parent_policy.Controller = ReboundController
        raise ValueError('injected wrapper unwind')
    try:
        with patch.object(feature_adapter, 'main', rebind):
            try:
                evidence_adapter.main()
            except ValueError as error:
                assert str(error) == 'injected wrapper unwind'
            else:
                raise AssertionError('Injected failure did not propagate')
        assert original_class.play is original_play
        assert ReboundController.play is rebound_play
    finally:
        parent_policy.Controller = original_class
    diagnostic = read(ROOT/plan['diagnosticProtocol']); base = ROOT/diagnostic['output']
    checked = 0; fixture = None
    for i in range(len(diagnostic['cases'])):
        for arm in ('parent', 'candidate'):
            rows = [json.loads(line) for line in
                (base/f'case-{i}-{arm}/turns.jsonl').read_text().splitlines()]
            assert rows
            for row in rows:
                audit_reserve(row, candidate=arm=='candidate'); checked += 1
                if arm == 'candidate' and fixture is None:
                    fixture = deepcopy(row)
    assert fixture is not None
    changes = {
        'wrong-reserve': lambda r: r['idleBeliefBudget'].update(searchReserveSeconds=1.),
        'wrong-feature': lambda r: r['elasticReserve'].update(enabled=False),
        'unearned-extension': lambda r: r['idleBeliefBudget'].update(extraSlices=1, initialWorlds=1),
        'belief-overshoot': lambda r: r.update(beliefSeconds=r['budgetSeconds']+1.),
        'foreign-error': lambda r: r.update(error='search integrity: corrupted tree', searchInterrupted=True),
        'native-restart': lambda r: r['uci'].update(restarts=1),
        'stale-snapshot': lambda r: r['snapshot'].update(size=r['currentWorlds']+1),
    }
    rejected = []
    for name, change in changes.items():
        row = deepcopy(fixture); change(row)
        try:
            audit_reserve(row, candidate=True)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(name)
        else:
            raise AssertionError('Corrupt reserve evidence accepted: '+name)
    # A valid extension can exceed the old one-second-reserve deadline while
    # staying inside the new deadline. This is a synthetic audit fixture only.
    row = deepcopy(fixture)
    row.update(budgetSeconds=5., beliefSeconds=4.2, currentWorlds=1, enumerationComplete=False)
    row['snapshot']['size'] = 1
    row['idleBeliefBudget'].update(initialWorlds=0, initialComplete=False,
        extraSlices=1, extraSeconds=3.2, recovered=True, finalWorlds=1, finalComplete=False)
    assert audit_reserve(row, candidate=True)['usedExtraBand'] == 1
    save(out/'result.json', dict(passed=True, realDiagnosticRows=checked,
        corruptionChecks=rejected, syntheticExtendedDeadlineAccepted=True,
        nativeCounterDelegationPassed=True, nativeCounterExceptionRestorePassed=True,
        newGames=0, strengthEvidence=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('contracts',))
    p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['dispatchAllowed']
    if args.stage:
        assert args.output is not None
        prerequisites(plan); contracts(plan, args.output); return
    with compute_slot(plan['id']) as fd:
        prerequisites(plan)
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan)
        state = dict(status='starting', attempts=[], stages={}, active=None)
        end = time.monotonic()+plan['wallSeconds']
        def record(**kw):
            state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out/'progress.json', state)
        record()
        try:
            save(out/'prerequisite-review.json', prerequisites(plan))
            save(out/'hardware.json', hardware_gate())
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest = out/'source-snapshot'/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, dest)
            manifest = read(ROOT/plan['manifest']); python = manifest['python']
            launch = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python]
            admission = HostAdmission(plan['hostAdmission'], [126,127,254,255], out/'host-admission')
            def run(label, command, timeout):
                prerequisites(plan); hardware_gate()
                record(status='waiting for host readiness', active=None, pending=label)
                admission.wait(label)
                remaining = end-time.monotonic()
                assert remaining > 0, 'Study wall limit'
                attempt = dict(label=label, status='running')
                state['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                try:
                    result = run_logged(command, out/label, 0,
                        timeout=min(timeout, remaining), slot_fd=fd)
                    attempt.update(result, status='completed' if result['returncode']==0 else 'failed')
                except BaseException as exc:
                    # The subprocess wrapper preserves execution.json even on
                    # timeout. Return its failed attempt so any already closed
                    # game is entered in the ledger before the runner stops.
                    execution = out/label/'execution.json'
                    result = read(execution) if execution.exists() else dict(
                        returncode=None, elapsedSeconds=0., peakProcessTreeRssBytes=0)
                    result['error'] = repr(exc)
                    attempt.update(result, status='failed')
                finally:
                    record(active=None)
                return result
            result = run('contracts', [*launch, __file__, '--plan', args.plan.resolve(),
                '--stage', 'contracts', '--output', out/'contracts'], 120)
            assert not result.get('error') and result['returncode']==0
            assert result['peakProcessTreeRssBytes']<6*1024**3
            assert read(out/'contracts/result.json')['passed']
            prerequisites(plan)
            games = []
            for phase in PHASES:
                expected = schedule(plan, phase); stage_games = []
                total = dict(games=0, expectedGames=len(expected), points=0, failures=0, partial=True)
                state['stages'][phase] = total; record()
                for seed, color in expected:
                    label = f'{phase}-{seed}-{color}'; folder = out/label/'game'
                    result = run(label, [*launch, ROOT/'benchmarks/misty_elastic_reserve_games/match.py',
                        '--plan', args.plan.resolve(), '--stage', phase, '--seed', str(seed),
                        '--color', color, '--output', folder], plan['gameSeconds'])
                    if not (folder/'summary.json').exists():
                        total['unreportedAttempts'] = total.get('unreportedAttempts',0)+1
                        record(); raise RuntimeError('Attempt without closed game: '+label)
                    game = read(folder/'summary.json')['games'][0]
                    entry = {k:v for k,v in game.items() if k!='metrics'}
                    games.append(entry); stage_games.append(entry); save(out/'games.json', games)
                    total.update(games=len(stage_games), points=sum(g['score'] or 0 for g in stage_games),
                        wins=sum(g['score']==1 for g in stage_games), draws=sum(g['score']==.5 for g in stage_games),
                        losses=sum(g['score']==0 for g in stage_games),
                        failures=sum(bool(g['failure']) or g['score'] is None for g in stage_games),
                        partial=len(stage_games)<len(expected))
                    record()  # Preserve outcome before any failure assertion.
                    assert not result.get('error') and result['returncode']==0
                    assert result['peakProcessTreeRssBytes']<6*1024**3
                    assert read(folder/'audit.json')['passed'] and not game['failure']
                    assert game['score'] is not None
                    prerequisites(plan)
                assert [(g['seed'],g['color']) for g in stage_games] == expected
                assert not total['partial'] and total['failures']==0
            prerequisites(plan)
            passed = state['stages']['parent-screen']['points'] >= 15
            save(out/'gate.json', dict(completed=True, passed=passed, stages=state['stages'],
                selected='elastic-reserve' if passed else None, goalAchieved=False,
                defaultChanged=False, automaticRosterLaunch=False, confirmationLaunched=False))
            record(status='completed; candidate not promoted')
        except BaseException as exc:
            record(status='failed; preserve evidence and stop', error=repr(exc), active=None)
            raise


if __name__ == '__main__':
    main()
