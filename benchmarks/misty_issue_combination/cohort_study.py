"""Prepared A/B/AB strength cohort; requires a separate registered protocol.

This runner does not dispatch itself, choose new parameters, promote a bot, or
start confirmation. Every arm must already have completed independent safety.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_validation.contracts import summarize
from benchmarks.misty_issue_combination.cohort_selection import ARMS, contracts, select


def read(path): return json.loads(Path(path).read_text())


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan)
    assert plan['status'] == 'registered' and plan['arms'] == list(ARMS)
    assert not plan['automaticConfirmation'] and not plan['automaticPromotion']
    assert plan['expectedGames'] == len(plan['games']) == 72
    assert len({(g['arm'], g['seed'], g['color']) for g in plan['games']}) == 72
    for arm in ARMS:
        schedule = [g for g in plan['games'] if g['arm'] == arm]
        assert len(schedule) == 24 and len({g['seed'] for g in schedule}) == 12
        assert all({g['color'] for g in schedule if g['seed'] == seed} == {'white', 'black'}
            for seed in {g['seed'] for g in schedule})
    # Eligibility is frozen by completed safety, never inferred from a partial
    # safety score, diagnostic policy change, or a favorable initial strength run.
    a_review = read(ROOT/plan['growthSafetyReview'])
    combined_review = read(ROOT/plan['tacticalSafetyReview'])
    assert a_review['passed'] and len(a_review['games']) == 8
    assert combined_review['passed'] and len(combined_review['games']) == 16
    assert a_review['candidateForfeits'] == a_review['opponentForfeits'] == 0
    assert combined_review['candidateForfeits'] == combined_review['opponentForfeits'] == 0
    assert all(sum(g['arm'] == arm for g in combined_review['games']) == 8 for arm in ('b', 'ab'))
    assert read(ROOT/plan['growthSafetyGate'])['safetyGatePassed']
    tactical_gate = read(ROOT/plan['tacticalSafetyGate'])
    assert tactical_gate['safetyGatePassed'] and tactical_gate['eligibleArms'] == ['b', 'ab']
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan)
        progress = dict(attempts=[], games=[], stages={}, partial=True,
            selected=None, goalAchieved=False, defaultChanged=False)
        generated = {}; end = time.monotonic()+plan['wallSeconds']
        def record(**kw):
            progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out/'progress.json', progress)
        def verify():
            pins = dict(plan['hashes'])
            for path in plan['artifactManifests']:
                for name, value in read(ROOT/path)['hashes'].items():
                    assert name not in pins or pins[name] == value
                    pins[name] = value
            observed = {name: sha(ROOT/name) for name in {**pins, **generated}}
            assert observed == {**pins, **generated}, 'Pinned source/artifact mismatch'
            return dict(checkedAt=datetime.now(timezone.utc).isoformat(), hashes=observed)
        try:
            save(out/'verified-inputs-before.json', verify())
            save(out/'hardware.json', hardware_gate())
            save(out/'selection-contracts.json', contracts())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest = out/'source-snapshot'/name; dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, dest)
            python = Path(read(ROOT/plan['manifest'])['python'])
            routes = {}
            for name, build in plan['buildRoutes'].items():
                path = out/(name+'-runtime.json')
                save(path, dict(arms=dict(combined=dict(build=build, combined=True))))
                generated[str(path.relative_to(ROOT))] = sha(path); routes[name] = path
            children = {}
            for arm in ARMS:
                spec = plan['candidates'][arm]
                prior = read(ROOT/spec['priorGamePlan'])
                bots = deepcopy(prior['bots'])
                assert set(bots) == {'candidate', 'parent'}
                assert bots['candidate']['adapter'] == spec['adapter']
                if arm != 'a': assert prior['candidateFeatures'] == spec['features']
                for name, route in [('candidate', spec['buildRoute']), ('parent', 'parent')]:
                    bot = bots[name]; assert bot['kind'] == 'bounded-misty'
                    flags = bot['flags']; index = flags.index('--correctness-plan')+1
                    original_route = (ROOT/flags[index]).resolve()
                    assert original_route.is_relative_to(ROOT)
                    old = read(original_route)['arms']['combined']
                    assert old == dict(build=plan['buildRoutes'][route], combined=True)
                    # Keep flag order and every value; only relocate the identical
                    # generated runtime manifest into this study's output.
                    flags[index] = str(routes[route])
                child = dict(plan, opponents=['parent'], candidateFeatures=spec['features'], bots=bots)
                path = out/(arm+'-matches.json'); save(path, child)
                generated[str(path.relative_to(ROOT))] = sha(path); children[arm] = path
            save(out/'frozen-manifest.json', dict(generatedHashes=generated,
                artifactManifests=plan['artifactManifests'], candidateParametersChanged=False))
            expected = {arm: [('parent', g['seed'], g['color']) for g in plan['games']
                if g['arm'] == arm] for arm in ARMS}
            games = {arm: [] for arm in ARMS}; audits = {arm: [] for arm in ARMS}
            attempts = {arm: [] for arm in ARMS}
            def score():
                totals = {arm: summarize(games[arm], audits[arm], attempts[arm], expected[arm]) for arm in ARMS}
                for arm, total in totals.items():
                    total.pop('goalScoreReached')
                    total['candidateForfeits'] = sum(a['candidateForfeits'] for a in audits[arm])
                    total['opponentForfeits'] = sum(a['opponentForfeits'] for a in audits[arm])
                    total['screenPassed'] = bool(not total['partial'] and total['cleanAudits']
                        and total['points'] >= 15 and not total['candidateForfeits'] and not total['opponentForfeits'])
                save(out/'screen-summary.json', dict(results=totals, games=games, audits=audits))
                record(stages={'screen:'+arm: total for arm, total in totals.items()})
                return totals
            score()
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            for item in plan['games']:
                arm = item['arm']; label = f"{arm}-screen-{item['seed']}-{item['color']}"
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label); remaining = end-time.monotonic(); assert remaining > 0
                attempt = dict(label=label, arm=arm, seed=item['seed'], color=item['color'], status='running')
                attempts[arm].append(attempt); progress['attempts'].append(attempt)
                record(status='running', pending=None, active=label)
                folder = out/label/'game'
                try:
                    execution = run_logged([python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python,
                        ROOT/plan['candidates'][arm]['matchRunner'], '--plan', children[arm],
                        '--opponent', 'parent', '--stage', 'screen', '--seed', item['seed'],
                        '--color', item['color'], '--output', folder], out/label, 0,
                        timeout=min(plan['screen']['maxGameSeconds'], remaining), slot_fd=fd)
                    attempt.update(**execution, status='completed' if execution['returncode'] == 0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed', error=repr(error)); raise
                finally: record(active=None)
                verify()
                if (folder/'summary.json').exists():
                    game = read(folder/'summary.json')['games'][0]
                    games[arm].append({k: v for k, v in game.items() if k != 'metrics'})
                    progress['games'].append(dict(arm=arm, stage='screen', **games[arm][-1]))
                    if (folder/'audit.json').exists(): audits[arm].append(read(folder/'audit.json'))
                    score()
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6*1024**3, label
                assert len(games[arm]) == len(audits[arm]) == len(attempts[arm])
                audit = audits[arm][-1]; game = games[arm][-1]
                assert audit['passed'] and game['failure'] is None
                assert audit['candidateForfeits'] == audit['opponentForfeits'] == 0
                if arm == 'a': assert audit['controlledGrowth']['exactConfiguration']
                else: assert audit['tacticalRefresh']['allTransactionChecksPassed']
            save(out/'verified-inputs-after.json', verify())
            totals = score(); selection = select(totals, plan['selectionTieOrder'])
            save(out/'gate.json', dict(integrityPassed=True, results=totals, **selection,
                next='Independent terminal audit, losses/wins and matched comparisons; at most one unchanged selected candidate may receive fresh five-opponent qualification and separate confirmation.'))
            record(status='completed; no promotion', partial=False, selected=selection['selected'])
        except BaseException as error:
            record(status='failed; preserve every attempt', error=repr(error), active=None); raise


if __name__ == '__main__': main()
