"""V3 fresh safety after a reviewed host stop; candidates and clocks unchanged."""
import argparse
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


def read(path): return json.loads(Path(path).read_text())


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan)
    assert plan['status'] == 'registered' and not plan['automaticStrengthLaunch']
    gate, review = (read(ROOT/plan[k]) for k in ('integrationGate', 'integrationReview'))
    assert gate['passed'] and gate['integrityPassed'] and review['passed']
    assert gate['eligibility'] == review['eligibility']
    assert review['completedProcesses'] == 42
    eligible = [x for x in ('b', 'ab') if review['eligibility'][x]['passed']]
    assert eligible and eligible == plan['eligibleArms']
    assert plan['expectedGames'] == len(plan['games']) == 8*len(eligible)
    assert len({(g['arm'], g['stage'], g['seed'], g['color']) for g in plan['games']}) == len(plan['games'])
    for arm in eligible:
        for stage in ('smoke', 'screen'):
            games = [g for g in plan['games'] if g['arm'] == arm and g['stage'] == stage]
            assert len(games) == 4
            seeds = {g['seed'] for g in games}; assert len(seeds) == 2
            assert all({g['color'] for g in games if g['seed'] == seed} == {'white', 'black'} for seed in seeds)
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    predecessor = read(ROOT/plan['failedPredecessorOutput']/'progress.json')
    previous_state = read(ROOT/'results/remote-jobs'/plan['failedPredecessorJob']/'state.json')
    assert previous_state['status'] == 'failed' and previous_state['exitCode'] == 1
    stop = read(ROOT/plan['predecessorReview'])
    assert stop['passed'] and not stop['safetyGatePassed'] and stop['partial']
    assert stop['failureKind'] == 'host admission before process launch'
    assert len(predecessor['games']) == len(stop['games']) == 14
    assert len(predecessor['attempts']) == 15 and stop['failedGameAttempts'] == 0
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in predecessor['attempts'])
    assert predecessor['error'] == "HostNotReady('Bounded host-readiness wait expired; no next game launched')"
    for path, digest in stop['evidenceHashes'].items(): assert sha(ROOT/path) == digest, path
    # No old result or seed is inherited; every validation game is fresh.
    old_protocol = read(ROOT/plan['failedPredecessorOutput']/'protocol.json')
    assert not ({g['seed'] for g in plan['games']} & {g['seed'] for g in old_protocol['games']})
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan); progress = dict(attempts=[], games=[], partial=True)
        end = time.monotonic()+plan['wallSeconds']; pins = {}
        def record(**kw):
            progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out/'progress.json', progress)
        def verify():
            artifacts = read(ROOT/plan['artifactManifest'])['hashes']
            for path, digest in {**plan['hashes'], **artifacts, **pins}.items():
                assert sha(ROOT/path) == digest, path
        try:
            verify(); save(out/'hardware.json', hardware_gate())
            for path in plan['hashes']:
                if path.startswith('benchmarks/') and path.endswith('.py'):
                    dst = out/'source-snapshot'/path
                    dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT/path, dst)
            python = Path(read(ROOT/plan['manifest'])['python'])
            launch = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python]
            routes = {}
            for name, build in [('parent', plan['parentBuild']+'/parent'),
                                ('candidate', plan['candidateBuild']+'/candidate')]:
                path = out/(name+'-runtime.json')
                save(path, dict(arms=dict(combined=dict(build=build, combined=True))))
                pins[str(path.relative_to(ROOT))] = sha(path); routes[name] = path
            children = {}
            for arm in eligible:
                flags = ['--tactical-refresh', *(['--controlled-growth'] if arm == 'ab' else [])]
                child = dict(plan, candidateFeatures=dict(tacticalRefresh=True, controlledGrowth=arm == 'ab'),
                    opponents=['parent'], bots={
                        'candidate': dict(kind='bounded-misty', label=plan['labels'][arm],
                            adapter='benchmarks/misty_tactical_refresh/adapter.py',
                            flags=[*flags, *plan['baseFlags'], '--seed-once', '--correctness-plan',
                                str(routes['candidate']), '--correctness-arm', 'combined']),
                        'parent': dict(kind='bounded-misty', label='Frozen Fogitos v4 parent',
                            adapter='benchmarks/misty_seed_once/adapter.py',
                            flags=[*plan['baseFlags'], '--seed-once', '--correctness-plan',
                                str(routes['parent']), '--correctness-arm', 'combined'])})
                path = out/(arm+'-matches.json'); save(path, child)
                pins[str(path.relative_to(ROOT))] = sha(path); children[arm] = path
            save(out/'frozen-manifest.json', dict(generatedHashes=pins,
                artifactManifest=plan['artifactManifest'], eligibleArms=eligible))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            def run(label, command, seconds):
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label); remaining = end-time.monotonic(); assert remaining > 0
                attempt = dict(label=label, status='running'); progress['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                try:
                    execution = run_logged(command, out/label, 0,
                        timeout=min(seconds, remaining), slot_fd=fd)
                    attempt.update(**execution, status='completed' if execution['returncode'] == 0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed', error=repr(error)); raise
                finally: record(active=None)
                verify()
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6*1024**3, label
            run('transaction-audit-contracts', [*launch, ROOT/'benchmarks/misty_tactical_refresh/game_contracts_v3.py',
                '--integration', ROOT/plan['integrationOutput'], '--fixtures', ROOT/plan['decisionPathFixtures'],
                '--output', out/'transaction-audit-contracts/result.json'],
                plan['contractSeconds'])
            contracts = read(out/'transaction-audit-contracts/result.json')
            assert contracts['passed'] and contracts['fixtureProjectionOnly']
            assert contracts['liveGameEndpointGateUnchanged'] and len(contracts['projections']) == 8
            assert contracts['decisionPathContractsPassed'] and contracts['rejectedDecisionCorruptions'] == 47
            assert len(contracts['acceptedDecisionCategories']) == 5
            for item in plan['games']:
                arm = item['arm']; assert arm in eligible
                label = f"{arm}-{item['stage']}-{item['seed']}-{item['color']}"
                folder = out/label/'game'
                run(label, [*launch, ROOT/'benchmarks/misty_tactical_refresh/game_match.py',
                    '--plan', children[arm], '--opponent', 'parent', '--stage', item['stage'],
                    '--seed', item['seed'], '--color', item['color'], '--output', folder],
                    plan[item['stage']]['maxGameSeconds'])
                game = read(folder/'summary.json')['games'][0]; audit = read(folder/'audit.json')
                assert audit['passed'] and game['score'] is not None and game['failure'] is None
                assert audit['candidateForfeits'] == audit['opponentForfeits'] == 0
                assert audit['tacticalRefresh']['allTransactionChecksPassed']
                progress['games'].append(dict(arm=arm, stage=item['stage'], safetyOnly=True,
                    **{k: v for k, v in game.items() if k != 'metrics'},
                    emergencies=audit['candidateEmergencyDecisions'],
                    parentEmergencies=audit['opponentEmergencyDecisions'],
                    refresh=audit['tacticalRefresh']))
                record(completedGames=len(progress['games']), pointsByArm={x: sum(g['score'] for g in progress['games'] if g['arm'] == x) for x in eligible})
            assert len(progress['games']) == 8*len(eligible)
            assert all(sum(g['arm'] == x for g in progress['games']) == 8 for x in eligible)
            verify()
            save(out/'gate.json', dict(passed=True, safetyGatePassed=True, eligibleArms=eligible,
                games=progress['games'], candidateForfeits=0, opponentForfeits=0,
                strengthEvidence=False, automaticStrengthLaunch=False, selected=False, defaultChanged=False,
                next='Independent terminal/clock/transaction audit and private-history game review before separate complete24-game screens. No promotion or automatic strength launch.'))
            record(status='completed; safety only', partial=False, safetyGatePassed=True)
        except BaseException as error:
            record(status='failed; preserve evidence', error=repr(error), active=None); raise


if __name__ == '__main__': main()
