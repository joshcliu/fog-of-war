"""Detach a registered, self-locking local study from the interactive tool session.

This only supervises execution. The study still owns its compute lock, source
checks, RSS watchdog and attempt ledger. A missing supervisor is never a retry.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.new')
    temporary.write_text(json.dumps(value, indent=2)+'\n')
    temporary.replace(path)


def inside(name):
    path = (ROOT/name).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Path must remain inside the repository')
    return path


def launch(plan_path):
    plan_path = inside(plan_path)
    plan = json.loads(plan_path.read_text())
    job_id = plan['id']
    if not job_id or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-_' for c in job_id):
        raise ValueError('Invalid study ID')
    if inside(plan['output']).exists():
        raise FileExistsError('Study output already exists; never resume or overwrite')
    runner = inside(plan['runner'])
    if not runner.is_file() or plan['wallSeconds'] <= 0:
        raise ValueError('Missing runner or wall budget')
    folder = ROOT/'results/local-jobs'/job_id
    folder.mkdir(parents=True, exist_ok=False)
    state = dict(id=job_id, status='dispatching', createdAt=now(),
                 plan=str(plan_path.relative_to(ROOT)), planSha256=digest(plan_path),
                 runnerSha256=digest(runner), python=sys.executable,
                 wallSeconds=plan['wallSeconds']+120, output=plan['output'])
    save(folder/'request.json', state)
    save(folder/'state.json', state)
    with (folder/'run.log').open('xb') as log:
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--worker', job_id],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True)
    save(folder/'launch.json', dict(pid=child.pid, launchedAt=now()))
    return dict(id=job_id, supervisorPid=child.pid, folder=str(folder))


def worker(job_id):
    folder = inside('results/local-jobs/'+job_id)
    state = json.loads((folder/'request.json').read_text())
    child = None
    try:
        plan_path = inside(state['plan'])
        assert digest(plan_path) == state['planSha256']
        plan = json.loads(plan_path.read_text())
        assert plan['id'] == job_id and not inside(plan['output']).exists()
        runner = inside(plan['runner'])
        assert digest(runner) == state['runnerSha256']
        command = [state['python'], '-u', str(runner), '--plan', str(plan_path)]
        child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                 start_new_session=True, close_fds=True)
        state.update(status='running', supervisorPid=os.getpid(), runnerPid=child.pid,
                     startedAt=now(), command=command)
        save(folder/'state.json', state)
        code = child.wait(timeout=state['wallSeconds'])
        state.update(status='completed' if code == 0 else 'failed', returncode=code)
    except BaseException as exc:
        state.update(status='failed', error=repr(exc))
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
        if child is not None:
            state['returncode'] = child.returncode
    finally:
        state['finishedAt'] = now()
        save(folder/'state.json', state)
    return 0 if state['status'] == 'completed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--plan', type=Path)
    group.add_argument('--worker')
    args = parser.parse_args()
    if args.worker:
        raise SystemExit(worker(args.worker))
    print(json.dumps(launch(args.plan)))


if __name__ == '__main__':
    main()
