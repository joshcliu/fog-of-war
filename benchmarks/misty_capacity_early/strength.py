"""Conditional full parent screen; never changes candidate or launches confirmation."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_validation.contracts import summarize as checked_summary


def summarize(plan, games, audits, attempts):
    expected = [('parent', g['seed'], g['color']) for g in plan['games']]
    result = checked_summary(games, audits, attempts, expected)
    result['screenPassed'] = not result['partial'] and result['cleanAudits'] and result['points'] >= 15
    result['goalComplete'] = False  # Immediate-parent screen is only one opponent.
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and len(plan['games']) == 24
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], games=[], audits=[], activeGame=None, promotion=False)

    def record(**kwargs):
        progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        progress['summary'] = summarize(plan, progress['games'], progress['audits'], progress['attempts'])
        save(out/'progress.json', progress)

    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['preflightJob'])
            gate = json.loads((ROOT/plan['preflightGate']).read_text())
            review = json.loads((ROOT/plan['preflightReview']).read_text())
            assert gate['passed'] and gate['protocolSha256'] == sha(ROOT/plan['preflightProtocol'])
            assert review['passed'] and review['gateSha256'] == sha(ROOT/plan['preflightGate'])
            assert review['identitySha256'] == sha(ROOT/plan['candidateIdentity'])
            harness = json.loads((ROOT/plan['harnessGate']).read_text())
            assert harness['passed'] and harness['cohortSha256'] == sha(args.plan)
            identity = json.loads((ROOT/plan['candidateIdentity']).read_text())
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            preflight = json.loads((ROOT/plan['preflightProtocol']).read_text())
            assert plan['candidateFlags'] == identity['flags'] == preflight['candidateFlags']
            assert plan['controlFlags'] == preflight['controlFlags']
            assert plan['overlay'] == preflight['overlay'] and plan['manifest'] == preflight['manifest']

            def verify():
                verify_files(plan)
                verify_files(manifest)
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
                verify_files(dict(expectedFilesSha256=review['evidenceHashes']))

            verify()
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            save(out/'frozen-candidate.json', dict(identity,
                screenProtocolSha256=sha(args.plan), preflightReviewSha256=sha(ROOT/plan['preflightReview'])))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            for index, spec in enumerate(plan['games']):
                verify()
                hardware_gate()
                label = f"screen-{spec['seed']}-{spec['color']}"
                record(status='waiting for host readiness', pendingGame=label)
                admission.wait(label)
                entry = dict(seed=spec['seed'], color=spec['color'], status='running')
                progress['attempts'].append(entry)
                record(status='screen', pendingGame=None, activeGame=label)
                folder = out/'matches'/label
                execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode', 'off', '--', manifest['python'], ROOT/'benchmarks/misty_capacity_early/strength_match.py',
                    '--plan', args.plan.resolve(), '--index', index, '--output', folder/'game'],
                    folder, 0, timeout=spec['wallSeconds'], slot_fd=slot)
                entry.update(status='completed' if execution['returncode']==0 else 'failed', **execution)
                if (folder/'game/summary.json').exists():
                    progress['games'].append(json.loads((folder/'game/summary.json').read_text())['games'][0])
                if (folder/'game/audit.json').exists():
                    progress['audits'].append(json.loads((folder/'game/audit.json').read_text()))
                record(activeGame=None, admissionSecondsCharged=admission.waited)
                assert execution['returncode'] == 0 and progress['summary']['cleanAudits'], 'Preserved failed attempt'
                assert execution['peakProcessTreeRssBytes'] < 6*1024**3
                print(json.dumps(progress['summary']), flush=True)
            verify()
            assert not progress['summary']['partial']
            record(status='complete; independent review required; no automatic next stage',
                next='Fresh unchanged-candidate strong-roster evaluation only if parent screen advances. '
                     'Any adjustment needs fresh protocol and seeds; no promotion or confirmation from this screen.')
    except BaseException as error:
        record(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
