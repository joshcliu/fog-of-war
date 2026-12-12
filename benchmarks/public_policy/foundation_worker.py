"""One bounded shard of private-observation public-policy exports."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_policy.foundation_review import audit_game, privacy_controls
from benchmarks.continuation_value.study_v3 import save, sha


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--inventory', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); ap.add_argument('--lane', type=int, required=True)
    ap.add_argument('--lanes', type=int, required=True); args = ap.parse_args()
    inventory = json.loads(args.inventory.read_text()); out = args.output
    out.mkdir(exist_ok=False); started = time.monotonic()
    control_ids = {g['id'] for g in inventory['games'] if g['teachers']}
    control_ids = set(sorted(control_ids)[:16]); receipts = []; distributions = defaultdict(Counter)
    games = inventory['games'][args.lane::args.lanes]
    for spec in games:
        path = ROOT/spec['path']; assert sha(path) == spec['sha256']
        replay = json.loads(path.read_text())
        exports = {s: export_actor(replay, s) for s in ('white', 'black')}
        audit = audit_game(replay, exports); controls = []
        if spec['id'] in control_ids:
            controls = [privacy_controls(replay, s, exports[s]) for s in spec['teachers']]
        rows = []
        for side in spec['teachers']:
            metadata = dict(game=spec['id'], group=spec['group'], split=spec['split'],
                            teacher=spec['teamIds'][side], side=side)
            rows += [dict(metadata=metadata, **row) for row in exports[side]]
            distributions[spec['split']+'|'+metadata['teacher']+'|'+side].update(audit[side])
        export = None
        if rows:
            target = out/(spec['id']+'.jsonl')
            with target.open('x') as f:
                for row in rows: f.write(json.dumps(row, sort_keys=True, allow_nan=False)+'\n')
            export = dict(path=str(target.relative_to(ROOT)), sha256=sha(target), rows=len(rows))
        receipts.append(dict(id=spec['id'], replaySha256=spec['sha256'], audit=audit,
                             export=export, controls=controls))
        assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 <= 2*1024**3, 'Worker RSS limit'
        assert time.monotonic()-started < 300, 'Worker elapsed limit'
    save(out/'receipt.json', dict(passed=True, lane=args.lane, lanes=args.lanes,
        affinity=sorted(os.sched_getaffinity(0)), games=receipts,
        distributions={k: dict(v) for k,v in distributions.items()},
        seconds=time.monotonic()-started, maximumRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024))


if __name__ == '__main__': main()
