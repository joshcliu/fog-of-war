"""User-requested process control, transmitted over the existing SSH session.

Never changes bot sources or signals a match. Interrupts only the owning study
runner after its complete result has been recorded and before the next match.
"""
import json
import gzip
import os
from pathlib import Path
import signal
import sys
import time
from datetime import datetime, timezone


def drain_failed_misty_starts(root, job_id, minimum, state):
    """Stop new fixtures after confirmed opponent startup errors. In-flight games drain."""
    runner = 'benchmarks/v7_overnight_field/resume_qualified_lanes.py'
    plan = 'benchmarks/plans/' + job_id + '.json'
    assert state['id'] == job_id and state['status'] == 'running'
    assert state['command'][-2:] == [runner, plan]
    out = root / 'results' / job_id
    ledger = [json.loads(s) for s in (out / 'confirm-closed.jsonl').read_text().splitlines() if s.strip()]
    examples = []
    for item in ledger:
        row = item.get('row', {})
        if row.get('opponent') != 'misty' or row['plies'] or not row['forfeit'] or row['forfeit'] == row['color']:
            continue
        with gzip.open(out / 'confirm' / row['id'] / 'replay.json.gz', 'rt') as f:
            diag = json.load(f).get('privateDiagnostics', {}).get(row['forfeit'], '')
        if 'Parent process has unexpected THP policy' in diag:
            examples.append(row['id'])
        if len(examples) == minimum:
            break
    if len(examples) < minimum or minimum < 2:
        raise RuntimeError('Repeated archived Misty launcher failure was not verified')
    owner = Path('/proc') / str(state['pid'])
    assert owner.stat().st_uid == os.getuid()
    assert b'remote_worker.py' in (owner / 'cmdline').read_bytes()
    children = (owner / 'task' / owner.name / 'children').read_text().split()
    supervisors = []
    for pid in children:
        proc = Path('/proc') / pid
        if proc.stat().st_uid == os.getuid() and (proc / 'cmdline').read_bytes().split(b'\0')[-3:-1] == [runner.encode(), plan.encode()]:
            supervisors.append(int(pid))
    if len(supervisors) != 1:
        raise RuntimeError('Expected exactly one field supervisor')
    with (out / 'admission-drain.json').open('x') as f:
        json.dump(dict(reason='Repeated duplicate THP-off wrapper for Misty', evidence=examples,
                       closedBeforeDrain=len(ledger), supervisor=supervisors[0]), f)
    os.kill(supervisors[0], signal.SIGINT)
    print('Stopped admissions on the verified supervisor. Active game processes were not signalled.')


def main():
    root = Path(sys.argv[1]).resolve()
    job_id, minimum = sys.argv[2], int(sys.argv[3])
    if not job_id or not all(c.isalnum() or c in '-_' for c in job_id) or minimum < 1:
        raise ValueError('Invalid stop request')
    folder = root / 'results/remote-jobs' / job_id
    state = json.loads((folder / 'state.json').read_text())
    if job_id == 'sketch5-v7-overnight-field-2026-11-24-v5':
        drain_failed_misty_starts(root, job_id, minimum, state)
        return
    command = state['command']
    plan_arg = command[command.index('--plan') + 1]
    plan_path = (root / plan_arg).resolve()
    assert plan_path.is_relative_to(root / 'benchmarks/plans')
    plan = json.loads(plan_path.read_text())
    progress_path = (root / plan['output'] / 'progress.json').resolve()
    assert progress_path.is_relative_to(root / 'results')
    scripts = [s for s in command if s.endswith('.py')]
    assert len(scripts) == 1
    worker = state['pid']
    proc = Path('/proc') / str(worker)
    assert proc.stat().st_uid == os.getuid()
    worker_cmd = (proc / 'cmdline').read_bytes()
    assert b'remote_worker.py' in worker_cmd and job_id.encode() in worker_cmd
    record_path = folder / f'user-stop-after-{minimum}.json'
    record = dict(requestedAt=datetime.now(timezone.utc).isoformat(), minimumGames=minimum,
                  workerPid=worker, reason='User requested shorter evaluation before other opponents',
                  initialProgress=json.loads(progress_path.read_text()), status='waiting for safe boundary')
    with record_path.open('x') as f:
        json.dump(record, f, indent=2)
    started = time.monotonic()
    while time.monotonic() - started < 3600:
        if not proc.exists():
            record['status'] = 'worker already exited; no signal'
            break
        progress = json.loads(progress_path.read_text())
        games = progress.get('stages', {}).get('confirmation', {}).get('games', 0)
        if (games >= minimum and progress.get('status') == 'waiting for host readiness'
                and progress.get('activeGame') is None):
            children = list(map(int, (proc / 'task' / str(worker) / 'children').read_text().split()))
            targets = []
            for pid in children:
                p = Path('/proc') / str(pid)
                try:
                    argv = (p / 'cmdline').read_bytes().split(b'\0')
                    if p.stat().st_uid == os.getuid() and scripts[0].encode() in argv and plan_arg.encode() in argv:
                        targets.append(pid)
                except FileNotFoundError:
                    pass
            assert len(targets) == 1, 'Ambiguous study process; no signal sent'
            pid = targets[0]
            # Freeze only the study supervisor, then recheck the boundary to
            # close the race with its next game launch. Bot processes are never
            # stopped or signalled by this operation.
            os.kill(pid, signal.SIGSTOP)
            try:
                for _ in range(100):
                    status = (Path('/proc') / str(pid) / 'status').read_text()
                    if any(line.startswith('State:') and 'T' in line for line in status.splitlines()):
                        break
                    time.sleep(.01)
                else:
                    raise RuntimeError('Study did not stop for boundary recheck')
                frozen = json.loads(progress_path.read_text())
                if (frozen.get('status') != 'waiting for host readiness'
                        or frozen.get('activeGame') is not None):
                    continue
                assert frozen['stages']['confirmation']['games'] >= minimum
                record.update(status='interrupted at closed-game boundary', studyPid=pid,
                              stoppedAt=datetime.now(timezone.utc).isoformat(), boundaryProgress=frozen)
                os.kill(pid, signal.SIGINT)
                break
            finally:
                os.kill(pid, signal.SIGCONT)
        time.sleep(.25)
    else:
        record['status'] = 'control wait expired; no signal'
    record['finishedAt'] = datetime.now(timezone.utc).isoformat()
    temp = record_path.with_suffix('.tmp')
    temp.write_text(json.dumps(record, indent=2) + '\n')
    temp.replace(record_path)
    print(json.dumps({k: v for k, v in record.items() if not k.endswith('Progress')}, indent=2), flush=True)


if __name__ == '__main__':
    main()
