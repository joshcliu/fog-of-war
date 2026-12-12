"""One-shot orchestration of two already registered post-screen jobs.

The waiter performs no bot work and holds no compute slot. Each child runner
acquires the existing compute lock itself. Never starts or resumes the screen.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def identity(pid):
    result = subprocess.run(
        ['ps', '-p', str(pid), '-o', 'lstart=', '-o', 'command='],
        text=True, capture_output=True, check=False,
    )
    if result.returncode == 1 and not result.stdout.strip():
        return None
    if result.returncode != 0:
        raise RuntimeError('Cannot verify prerequisite process identity')
    return result.stdout.strip()


def main():
    if len(sys.argv) != 2:
        raise SystemExit('Usage: followup.py FOLLOWUP_MANIFEST')
    spec = read(sys.argv[1])
    out = ROOT / spec['output']
    out.mkdir(parents=True, exist_ok=False)
    (out / 'manifest.json').write_text(json.dumps(spec, indent=2) + '\n')
    state = dict(pid=os.getpid(), stage='waiting', startedAt=datetime.now(timezone.utc).isoformat(),
                 targetPid=spec['targetPid'], attempts=[], candidateChanged=False, newGames=0)

    def record(**values):
        state.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        temp = out / 'progress.json.tmp'
        temp.write_text(json.dumps(state, indent=2) + '\n')
        temp.replace(out / 'progress.json')

    def verify():
        for name, digest in spec['hashes'].items():
            actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            if actual != digest:
                raise RuntimeError('Registered follow-up input changed: ' + name)

    record(status='waiting for the specific live screen process')
    try:
        verify()
        current = identity(spec['targetPid'])
        if current != spec['targetIdentity']:
            raise RuntimeError('Target was not the declared live process at attachment')
        start = time.monotonic()
        while True:
            current = identity(spec['targetPid'])
            if current is None:
                break
            if current != spec['targetIdentity']:
                raise RuntimeError('Target PID was reused; manual review required')
            if time.monotonic() - start > spec['maximumWaitSeconds']:
                record(status='wait expired; target left untouched')
                return
            record(status='waiting for the specific live screen process')
            time.sleep(20)
        screen = read(ROOT / spec['screenProtocol'])
        screen_state = read(ROOT / screen['output'] / 'progress.json')
        gate = read(ROOT / screen['output'] / 'gate.json')
        if not (screen_state['status'] == 'completed' and screen_state['active'] is None
                and gate['summary']['completedGames'] == 24
                and gate['summary']['technicalFailures'] == 0
                and gate['summary']['forfeits'] == 0):
            raise RuntimeError('Screen did not complete cleanly; no follow-up launched')
        for stage in spec['stages']:
            verify()
            plan = read(ROOT / stage['plan'])
            if (ROOT / plan['output']).exists():
                raise RuntimeError('Follow-up output already exists; refusing duplication: ' + stage['id'])
            command = [sys.executable, str(ROOT / stage['runner']), '--plan', str(ROOT / stage['plan'])]
            attempt = dict(id=stage['id'], command=command, status='running')
            state['attempts'].append(attempt)
            record(status='running registered follow-up', stage=stage['id'])
            with (out / (stage['id'] + '.stdout.txt')).open('x') as stdout, \
                    (out / (stage['id'] + '.stderr.txt')).open('x') as stderr:
                # The registered runner owns timeouts, memory limits and compute lock.
                result = subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=stderr, check=False)
            attempt.update(status='completed' if result.returncode == 0 else 'failed', returncode=result.returncode)
            record()
            if result.returncode != 0:
                raise RuntimeError('Registered follow-up failed; evidence preserved: ' + stage['id'])
            report = read(ROOT / plan['output'] / stage['result'])
            if stage['requirePassed'] and not report['passed']:
                raise RuntimeError('Required audit did not pass: ' + stage['id'])
            attempt['gatePassed'] = bool(report['passed'])
            record()
        record(status='completed', stage=None)
    except BaseException as exc:
        record(status='stopped; review required', error=repr(exc))
        raise


if __name__ == '__main__':
    main()
