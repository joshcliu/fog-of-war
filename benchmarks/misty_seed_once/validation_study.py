"""Five-opponent validation of one terminal, independently audited repair cohort.

No candidate is selected or launched by import. A separate protocol must bind
the selection, artifacts, independent review and fresh seeds before execution.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_seed_once.validation import select_completed, validate_binding
from benchmarks.misty_validation.contracts import all_opponents_pass, schedule, summarize
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def source_records(source):
    return {f'{arm}-{phase}': read(ROOT/source['output']/f'{arm}-{phase}-games.json')
            for arm in source['arms'] for phase in ('safety-short', 'safety-normal', 'screen')}


def review_contract(plan, source, review, selected, protocol_hash, progress_hash, runner_hash, harness):
    assert plan['sourceJob'] == source['id']
    assert review['passed'] and review['terminalVerified'] and review['games'] == 64
    assert review['failures'] == 0 and review['selectedArm'] == selected
    assert review['sourceProtocolSha256'] == protocol_hash
    assert review['progressSha256'] == progress_hash
    assert harness['passed'] and harness['newGames'] == 0
    assert harness['dispatchSourceSha256'] == runner_hash


def verify_frozen(plan, source, roster, manifest, selected):
    verify_files(plan)
    verify_files(source)
    verify_files(manifest)
    pins = plan['expectedFilesSha256']
    for name, digest in source['expectedFilesSha256'].items():
        assert pins[name] == digest
    needed = [plan[key] for key in ('sourceProtocol', 'sourceProgress', 'terminalReview', 'roster',
                                    'manifest', 'candidateManifest', 'harnessGate', 'selectionHarnessGate')]
    needed += [str(Path(source['output'])/f'{arm}-{phase}-games.json')
               for arm in source['arms'] for phase in ('safety-short', 'safety-normal', 'screen')]
    needed.append(str(Path(source['output'])/'preflight-gate.json'))
    assert all(name in pins for name in needed)
    candidate = read(ROOT/plan['candidateManifest'])
    assert plan['candidateManifest'] == str(Path(source['output'])/(selected+'-manifest.json'))
    assert all(pins[name] == digest for name, digest in candidate['hashes'].items())
    verify_files(dict(expectedFilesSha256=candidate['hashes']))
    verify_files(dict(expectedFilesSha256=roster['localProvenanceAudit']['filesSha256']))
    for bot in roster['opponents']:
        assert sha(ROOT/bot['sourceProtocol']) == bot['sourceProtocolSha256']
        if 'binary' in bot:
            assert sha(ROOT/bot['binary']) == bot['binarySha256']
        if 'adapter' in bot:
            assert sha(ROOT/bot['adapter']) == bot['adapterSha256']
        if bot['id'] == 'adaptive':
            prior = read(ROOT/bot['sourceProtocol'])
            prefix = str(Path(bot['binary']).parents[2])+'/'
            assets = {k: v for k, v in prior['expectedFilesSha256'].items() if k.startswith(prefix)}
            assert bot['binary'] in assets and len(assets) >= 7
            verify_files(dict(expectedFilesSha256=assets))
        if 'runtimePins' in bot:
            verify_files(dict(expectedFilesSha256=bot['runtimePins']))
        if 'identity' in bot:
            assert sha(ROOT/bot['identity']) == bot['identitySha256']
            identity = read(ROOT/bot['identity'])
            if bot['kind'] == 'bounded-misty':
                assert identity['flags'] == bot['flags']
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        if 'runtimeManifest' in bot:
            assert bot['runtimeManifest'] == plan['manifest']
            assert sha(ROOT/bot['runtimeManifest']) == bot['runtimeManifestSha256']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert sys.platform == 'linux' and plan['status'] == 'registered'
    out = ROOT/plan['output']
    assert out.resolve().is_relative_to(ROOT/'results')
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting', attempts=[], stages={}, activeGame=None, pendingGame=None,
                 confirmation=False, promotion=False, candidateChanged=False, goalVerified=False)

    def record(**values):
        state['failedAttempts'] = sum(attempt.get('returncode') not in (None, 0)
                                      for attempt in state['attempts'])
        state.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)

    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['sourceJob'])
            source = read(ROOT/plan['sourceProtocol'])
            assert plan['sourceProgress'] == str(Path(source['output'])/'progress.json')
            prior = read(ROOT/plan['sourceProgress'])
            selected = select_completed(source, prior, source_records(source))
            roster = read(ROOT/plan['roster'])
            manifest = read(ROOT/plan['manifest'])
            full_schedule = validate_binding(plan, source, roster, selected, ROOT)
            review_contract(plan, source, read(ROOT/plan['terminalReview']), selected,
                            sha(ROOT/plan['sourceProtocol']), sha(ROOT/plan['sourceProgress']),
                            sha(Path(__file__)), read(ROOT/plan['harnessGate']))
            selection_gate = read(ROOT/plan['selectionHarnessGate'])
            assert selection_gate['passed'] and selection_gate['newGames'] == 0
            preflight = read(ROOT/source['output']/'preflight-gate.json')
            assert preflight['passed'] and preflight['cliAndWireContracts']

            def verify():
                verify_frozen(plan, source, roster, manifest, selected)

            verify()
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            save(out/'frozen-candidate.json', dict(protocolSha256=sha(args.plan), selectedArm=selected,
                candidate=plan['bots']['candidate'], sourceProtocolSha256=sha(ROOT/plan['sourceProtocol']),
                candidateManifestSha256=sha(ROOT/plan['candidateManifest']),
                candidateFiles=read(ROOT/plan['candidateManifest'])['hashes'], defaultChanged=False))
            save(out/'registered-schedule.json', full_schedule)
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            deadline = time.monotonic()+plan['resources']['maximumRuntimeSeconds']
            for stage in plan['stageOrder']:
                games = {name: [] for name in plan['opponents']}
                audits = {name: [] for name in plan['opponents']}
                attempts = {name: [] for name in plan['opponents']}

                def tally():
                    totals = {name: summarize(games[name], audits[name], attempts[name],
                        [key for key in schedule(plan, stage) if key[0] == name]) for name in plan['opponents']}
                    save(out/(stage+'-summary.json'), dict(results=totals, games=games, audits=audits))
                    state['stages'].update({stage+':'+name: value for name, value in totals.items()})
                    record(admissionSecondsCharged=admission.waited)
                    return totals

                tally()
                for opponent, seed, color in schedule(plan, stage):
                    verify()
                    hardware_gate()
                    assert time.monotonic() < deadline, 'Registered run budget exhausted'
                    label = f'{stage}-{opponent}-{seed}-{color}'
                    pending = dict(stage=stage, opponent=opponent, seed=seed, color=color)
                    record(status='waiting for host readiness', pendingGame=pending)
                    admission.wait(label)
                    remaining = deadline-time.monotonic()
                    assert remaining > 0, 'Registered run budget exhausted before game'
                    entry = dict(**pending, status='running')
                    state['attempts'].append(entry)
                    attempts[opponent].append(entry)
                    record(status=stage, activeGame=entry, pendingGame=None)
                    folder = out/'matches'/label
                    # The tested general match path supports unchanged timing
                    # and all frozen native/Misty interfaces; no timing flag is
                    # introduced into this repair candidate.
                    execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--',
                        manifest['python'], ROOT/'benchmarks/misty_timing_validation/match.py', '--plan', args.plan.resolve(),
                        '--opponent', opponent, '--stage', stage, '--seed', seed, '--color', color, '--output', folder/'game'],
                        folder, 0, timeout=min(plan[stage]['maxGameSeconds'], remaining), slot_fd=slot)
                    entry.update(status='completed' if execution['returncode'] == 0 else 'failed', **execution)
                    if (folder/'game/summary.json').exists():
                        games[opponent].append(read(folder/'game/summary.json')['games'][0])
                    if (folder/'game/audit.json').exists():
                        audits[opponent].append(read(folder/'game/audit.json'))
                    totals = tally()
                    assert execution['returncode'] == 0 and totals[opponent]['cleanAudits'], 'Failed attempt retained; no reroll'
                    assert execution['peakProcessTreeRssBytes'] < plan['resources']['aggregateRssGateGiB']*1024**3
                    record(activeGame=None)
                    print(stage, opponent, json.dumps(totals[opponent]), flush=True)
                assert all(not total['partial'] and total['cleanAudits'] for total in totals.values())
            verify()
            record(status='complete; independent terminal audit required', scoreThresholdsReached=all_opponents_pass(totals))
    except BaseException as error:
        record(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
