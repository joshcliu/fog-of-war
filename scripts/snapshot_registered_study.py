"""Read closed games when a registered plan and detached job have different IDs.

Uses remote_compute's authenticated, read-only transport. No source deployment,
job control, credentials, or canonical result overwrite. Pin the exact remote
plan bytes and path instead of assuming that a job ID is its protocol ID.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import completed_game_snapshot
import remote_compute


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--limit', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--stage', choices=('smoke', 'safety', 'screen', 'confirmation'),
                        default='screen')
    args = parser.parse_args()
    root = remote_compute.ROOT
    path = args.plan.resolve()
    if not path.is_relative_to(root/'benchmarks/plans'):
        parser.error('Plan must be inside benchmarks/plans')
    plan_bytes = path.read_bytes()
    plan = json.loads(plan_bytes)
    if plan.get('status') != 'registered':
        parser.error('Only registered plans may be inspected')
    if not args.job or any(not (c.isalnum() or c in '-_') for c in args.job):
        parser.error('Invalid job ID')
    original = "plan=json.loads(read(plan_path));assert plan['id']==job"
    reader = completed_game_snapshot.REMOTE_READER
    if reader.count(original) != 1:
        raise RuntimeError('Snapshot reader changed; review this adapter before use')
    replacement = '\n'.join([
        "assert state['id']==job, 'Detached job identity differs'",
        f"assert plan_path==root/{str(path.relative_to(root))!r}, 'Unexpected protocol path'",
        "plan_bytes=read(plan_path)",
        f"assert hashlib.sha256(plan_bytes).hexdigest()=={hashlib.sha256(plan_bytes).hexdigest()!r}, 'Protocol bytes differ'",
        "plan=json.loads(plan_bytes)",
        f"assert plan['id']=={plan['id']!r} and plan['status']=='registered', 'Protocol identity differs'",
    ])
    completed_game_snapshot.REMOTE_READER = reader.replace(original, replacement)
    sys.argv = [str(root/'scripts/remote_compute.py'), 'snapshot-games',
                '--id', args.job, '--limit', str(args.limit),
                '--snapshot-stage', args.stage, '--snapshot-integrity']
    remote_compute.main()


if __name__ == '__main__':
    main()
