"""Fresh five-opponent validation after a complete, independently reviewed screen.

No protocol is bound or launched by importing this runner. A registered plan must
pin the terminal selection evidence and fresh seeds before it can execute.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_timing_validation.dispatch import select_completed, validate_binding
from benchmarks.misty_validation.contracts import all_opponents_pass, schedule, summarize
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha


def read(path): return json.loads(Path(path).read_text())


def frozen_checks(plan, source, roster, manifest):
    """Rehash Linux executable dependencies, including both native opponents."""
    verify_files(plan); verify_files(source); verify_files(manifest)
    for name, digest in source['expectedFilesSha256'].items():
        assert plan['expectedFilesSha256'][name] == digest
    required = [plan[k] for k in ('sourceProtocol', 'sourceProgress', 'terminalReview', 'roster', 'manifest', 'harnessGate')]
    required += [str(Path(source['output'])/(stage+'-summary.json')) for stage in source['stageOrder']]
    assert all(name in plan['expectedFilesSha256'] for name in required)
    verify_files(dict(expectedFilesSha256=roster['localProvenanceAudit']['filesSha256']))
    for bot in roster['opponents']:
        assert sha(ROOT/bot['sourceProtocol']) == bot['sourceProtocolSha256']
        if 'binary' in bot: assert sha(ROOT/bot['binary']) == bot['binarySha256']
        if 'adapter' in bot: assert sha(ROOT/bot['adapter']) == bot['adapterSha256']
        if bot['id'] == 'adaptive':
            old = read(ROOT/bot['sourceProtocol'])
            prefix = str(Path(bot['binary']).parents[2])+'/'
            assets = {k:v for k,v in old['expectedFilesSha256'].items() if k.startswith(prefix)}
            assert bot['binary'] in assets and len(assets) >= 7
            verify_files(dict(expectedFilesSha256=assets))
        if 'runtimePins' in bot: verify_files(dict(expectedFilesSha256=bot['runtimePins']))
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
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a = p.parse_args()
    plan = read(a.plan); assert sys.platform == 'linux' and plan['status'] == 'registered'
    out = ROOT/plan['output']; assert out.resolve().is_relative_to(ROOT/'results')
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], stages={}, activeGame=None, pendingGame=None,
                    confirmation=False, promotion=False, candidateChanged=False, goalVerified=False)
    def record(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat()); save(out/'progress.json', progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['sourceJob'])
            source = read(ROOT/plan['sourceProtocol']); prior = read(ROOT/plan['sourceProgress'])
            assert plan['sourceProgress'] == str(Path(source['output'])/'progress.json')
            summaries = {stage:read(ROOT/source['output']/(stage+'-summary.json')) for stage in source['stageOrder']}
            selected = select_completed(source, prior, summaries)
            roster = read(ROOT/plan['roster']); manifest = read(ROOT/plan['manifest'])
            full_schedule = validate_binding(plan, source, roster, selected)
            review = read(ROOT/plan['terminalReview']); gate = read(ROOT/plan['harnessGate'])
            assert review['passed'] and review['terminalVerified'] and review['games'] == 96
            assert review['sourceProtocolSha256'] == sha(ROOT/plan['sourceProtocol'])
            assert review['progressSha256'] == sha(ROOT/plan['sourceProgress']) and review['selectedArm'] == selected
            assert gate['passed'] and gate['newGames'] == 0 and gate['dispatchSourceSha256'] == sha(Path(__file__))
            def verify(): frozen_checks(plan, source, roster, manifest)
            verify(); save(out/'protocol.json', plan); save(out/'hardware.json', hardware_gate())
            save(out/'frozen-candidate.json', dict(protocolSha256=sha(a.plan), selectedArm=selected,
                candidate=plan['bots']['candidate'], sourceProtocolSha256=sha(ROOT/plan['sourceProtocol']),
                terminalReviewSha256=sha(ROOT/plan['terminalReview']), manifestSha256=sha(ROOT/plan['manifest']),
                candidateFiles=source['expectedFilesSha256'], defaultChanged=False))
            save(out/'registered-schedule.json', full_schedule)
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            for stage in plan['stageOrder']:
                games = {n:[] for n in plan['opponents']}; audits = {n:[] for n in plan['opponents']}
                attempts = {n:[] for n in plan['opponents']}
                def tally():
                    totals = {n:summarize(games[n], audits[n], attempts[n],
                              [k for k in schedule(plan, stage) if k[0] == n]) for n in plan['opponents']}
                    save(out/(stage+'-summary.json'), dict(results=totals, games=games, audits=audits))
                    progress['stages'].update({stage+':'+n:v for n,v in totals.items()})
                    record(admissionSecondsCharged=admission.waited)
                    return totals
                tally()
                for opponent, seed, color in schedule(plan, stage):
                    verify(); hardware_gate(); label = f'{stage}-{opponent}-{seed}-{color}'
                    pending = dict(stage=stage, opponent=opponent, seed=seed, color=color)
                    record(status='waiting for host readiness', pendingGame=pending)
                    admission.wait(label)
                    entry = dict(**pending, status='running'); progress['attempts'].append(entry); attempts[opponent].append(entry)
                    record(status=stage, activeGame=entry, pendingGame=None)
                    folder = out/'matches'/label
                    execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--',
                        manifest['python'], ROOT/'benchmarks/misty_timing_validation/match.py', '--plan', a.plan.resolve(),
                        '--opponent', opponent, '--stage', stage, '--seed', seed, '--color', color, '--output', folder/'game'],
                        folder, 0, timeout=plan[stage]['maxGameSeconds'], slot_fd=slot)
                    entry.update(status='completed' if execution['returncode'] == 0 else 'failed', **execution)
                    if (folder/'game/summary.json').exists(): games[opponent].append(read(folder/'game/summary.json')['games'][0])
                    if (folder/'game/audit.json').exists(): audits[opponent].append(read(folder/'game/audit.json'))
                    totals = tally()
                    assert execution['returncode'] == 0 and totals[opponent]['cleanAudits'], 'Failed attempt retained; no reroll'
                    assert execution['peakProcessTreeRssBytes'] < 6*1024**3
                    record(activeGame=None)
                    print(stage, opponent, json.dumps(totals[opponent]), flush=True)
                assert all(not t['partial'] and t['cleanAudits'] for t in totals.values())
            verify()
            record(status='complete; independent terminal audit required', scoreThresholdsReached=all_opponents_pass(totals))
    except BaseException as error:
        record(status='stopped; review required', error=repr(error)); raise


if __name__ == '__main__': main()
