"""Serialize timed games, model fitting, and builds on this research machine.

The OS releases the advisory lock if the owner exits. All cooperating research
commands must use the same repository lock; metadata is informational only.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'results' / '.compute-slot.lock'


@contextmanager
def compute_slot(label):
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open('a+') as handle:
        print(f'Waiting for compute slot: {label}', flush=True)
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        handle.truncate()
        json.dump({'pid': os.getpid(), 'label': label,
                   'startedAt': datetime.now(timezone.utc).isoformat()}, handle)
        handle.flush()
        print(f'Acquired compute slot: {label}', flush=True)
        try:
            yield handle.fileno()
        finally:
            handle.seek(0)
            handle.truncate()
            handle.flush()
            fcntl.flock(handle, fcntl.LOCK_UN)
            print(f'Released compute slot: {label}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command and command[0] == '--':
        command = command[1:]
    if not command:
        parser.error('A command is required after --')
    with compute_slot(args.label) as lock_fd:
        result = subprocess.run(command, cwd=ROOT, pass_fds=(lock_fd,))
    raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
