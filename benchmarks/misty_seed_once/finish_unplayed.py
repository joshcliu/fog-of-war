"""Explicitly amended continuation: six never-started games, no rerolls.

The failed original cohort remains immutable. This runner requires a separate
user-approval record bound to this protocol and never selects/promotes a bot.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def remaining(source, progress):
    from benchmarks.misty_seed_once.validation import diagnostic_labels, source_schedule
    expected = source_schedule(source)
    names = diagnostic_labels(source)
    labels = names + [f'{a}-{p}-{s}-{c}' for a, p, s, c in expected]
    attempts = progress['attempts']
    assert [a['id'] for a in attempts] == labels[:len(attempts)]
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
    done = len(attempts)-len(names)
    assert done == 58
    assert progress['error'] == "HostNotReady('Bounded host-readiness wait expired; no next game launched')"
    assert progress['active'] is None and progress['pending'] == labels[len(attempts)]
    assert progress['selected'] is None
    pending = expected[done:]
    assert pending == [('combined', 'screen', seed, color)
                       for seed in (2406110, 2406111, 2406112) for color in ('white', 'black')]
    return pending


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--approval', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan); approval = read(args.approval)
    assert approval['approved'] is True and approval['protocolSha256'] == sha(args.plan)
    assert approval['scope'] == 'finish-only-original-six-unplayed-games'
    source = read(ROOT/plan['originalProtocol']); old = ROOT/source['output']
    progress = read(old/'progress.json'); schedule = remaining(source, progress)
    assert plan['resources'] == source['resources'] and plan['hostAdmission'] == source['hostAdmission']
    old_job = read(ROOT/'results/remote-jobs'/source['id']/'state.json')
    assert old_job['status'] == 'failed' and old_job['exitCode'] == 1
    proc = Path('/proc')/str(old_job['pid'])/'cmdline'
    if proc.exists():
        cmd = proc.read_bytes()
        assert not (b'remote_worker.py' in cmd and source['id'].encode() in cmd)
    audit = read(ROOT/plan['terminalFailureAudit'])
    assert audit['passed'] and audit['terminalFailureVerified'] and audit['games'] == 58
    assert audit['playedGameFailures'] == 0 and audit['unplayedGames'] == 6
    assert audit['rawProgressSha256'] == sha(old/'progress.json')
    for arm, phase, seed, color in schedule:
        assert not (old/f'{arm}-{phase}-{seed}-{color}').exists()
    from benchmarks.compute_slot import compute_slot
    from benchmarks.run_depth_eval import verify_files
    from benchmarks.sketch5_parallel import run_logged, hardware_gate, save
    from benchmarks.host_admission import HostAdmission
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], games=[], selected=None)
    def record(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat()); save(out/'progress.json', state)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            save(out/'protocol.json', plan); save(out/'approval.json', approval)
            save(out/'hardware.json', hardware_gate())
            pins = {}
            for arm in source['arms']:
                pins.update(read(old/(arm+'-manifest.json'))['hashes'])
            child = old/'combined-matches.json'
            def verify():
                verify_files(plan); verify_files(source)
                for name, digest in pins.items(): assert sha(ROOT/name) == digest, name
                assert sha(old/'progress.json') == audit['rawProgressSha256']
            verify()
            # Preserve the original TOTAL admission allowance conservatively:
            # one extra second per successful logged gate, and the full 900 s
            # debit for the failed gate. This does not reset pressure/wait limits.
            logs = list((old/'host-admission').glob('*.jsonl'))
            debit = 0.
            for log in logs:
                rows = [json.loads(line) for line in log.read_text().splitlines()]
                assert rows
                last = rows[-1]
                if log.stem == progress['pending']:
                    debit += source['hostAdmission']['maximumWaitPerGateSeconds']
                else:
                    assert last['eligible'] and last['consecutive'] >= source['hostAdmission']['consecutiveSamples']
                    debit += math.ceil(last['elapsedSeconds'])+1
            assert len(logs) == len(progress['attempts'])+1
            assert debit < source['hostAdmission']['maximumTotalWaitSeconds']
            admission = HostAdmission(source['hostAdmission'], source['resources']['cpuAffinity'], out/'host-admission')
            admission.waited = debit
            save(out/'prior-wait-debit.json', dict(seconds=debit, gates=len(logs), conservative=True))
            manifest = read(ROOT/source['manifest']); python = manifest['python']
            for arm, phase, seed, color in schedule:
                label = f'{arm}-{phase}-{seed}-{color}'; folder = out/label/'game'
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label)
                entry = dict(id=label, status='running'); state['attempts'].append(entry)
                record(status='running', pending=None, active=label)
                command = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python,
                    ROOT/'benchmarks/misty_seed_once/match.py', '--plan', child,
                    '--opponent', 'parent', '--stage', 'screen', '--seed', seed, '--color', color, '--output', folder]
                execution = run_logged(command, out/label, 0, timeout=source['screen']['maxGameSeconds'], slot_fd=slot)
                entry.update(execution, status='completed' if execution['returncode'] == 0 else 'failed')
                record(active=None)
                assert execution['returncode'] == 0
                assert execution['peakProcessTreeRssBytes'] < source['resources']['aggregateRssGateGiB']*1024**3
                game = read(folder/'summary.json')['games'][0]; checked = read(folder/'audit.json')
                assert checked['passed'] and not game['failure'] and game['score'] is not None
                state['games'].append({k: v for k, v in game.items() if k != 'metrics'})
                record(completedGames=len(state['games']), points=sum(g['score'] for g in state['games']))
                verify()
            save(out/'gate.json', dict(passed=True, completedGames=6, originalCombinedGames=18,
                originalCombinedPoints=12., addedPoints=state['points'], combinedPoints=12.+state['points'],
                originalInfrastructureFailures=1, selected=None, defaultChanged=False, confirmationLaunched=False,
                next='Independent amended full-cohort audit before any selection or new validation.'))
            record(status='completed; independent amended cohort audit required')
    except BaseException as exc:
        record(status='failed; preserve evidence and stop for review', error=repr(exc), active=None)
        raise


if __name__ == '__main__':
    main()
