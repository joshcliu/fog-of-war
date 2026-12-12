"""Freeze old training families and genuinely new public evaluation families.

No score, result, reason, clock, hidden position or model prediction participates
in selection. Whole move transcripts are used solely to detect duplicate games
and shared openings, not as predictor inputs.
"""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def group_records(records):
    parent = {r['id']: r['id'] for r in records}
    if len(parent) != len(records):
        raise ValueError('IDs must be deduplicated before grouping')

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join(a, b):
        a, b = find(a), find(b)
        parent[max(a, b)] = min(a, b)

    seen = {}
    pairings = defaultdict(list)
    for row in records:
        moves = tuple(row['moves'])
        keys = [('full', moves)]
        if len(moves) >= 24:
            keys.append(('prefix24', moves[:24]))
        for key in keys:
            if key in seen:
                join(row['id'], seen[key])
            else:
                seen[key] = row['id']
        pairing = tuple(sorted(tuple(x) for x in row['teams']))
        pairings[pairing].append((datetime.fromisoformat(row['createdAt']).timestamp(), row['id']))
    for entries in pairings.values():
        entries.sort()
        for (ta, a), (tb, b) in zip(entries, entries[1:]):
            if tb - ta <= 1800:
                join(a, b)
    return {key: find(key) for key in parent}


def split_records(records, old_splits, seed):
    groups = group_records(records)
    old_groups = {groups[key] for key in old_splits}
    result = []
    for row in sorted(records, key=lambda r: r['id']):
        identity = row['id']
        if identity in old_splits:
            split = 'train' if old_splits[identity] == 'train' else 'excluded_prior_holdout'
        elif groups[identity] in old_groups:
            split = 'excluded_prior_family'
        else:
            bit = int(hashlib.sha256(f'{seed}:{groups[identity]}'.encode()).hexdigest()[:8], 16) % 2
            split = 'validation' if bit == 0 else 'test'
        result.append(dict(id=identity, group=groups[identity], split=split))
    return result


def build(old_inventory_path, fresh_folder, seed):
    old = json.loads(old_inventory_path.read_text())
    fresh = json.loads((fresh_folder / 'manifest.json').read_text())
    plan = json.loads((fresh_folder / 'plan.json').read_text())
    assert fresh['bothTop20'] and fresh['activeVersionsOnly']
    assert hashlib.sha256((fresh_folder / 'plan.json').read_bytes()).hexdigest() == fresh['planSha256']
    teams = {x['id']: x for x in plan['teams']}
    items = {r['id']: r for r in old['games']}
    for row in fresh['games']:
        if row['id'] in items:
            assert row['sha256'] == items[row['id']]['sha256']
        else:
            items[row['id']] = row
        assert all(row[side + 'PlayerId'] in teams and
                   row[side + 'Version'] == teams[row[side + 'PlayerId']]['activeVersion']
                   for side in ('white', 'black'))
    records = []
    for row in items.values():
        raw = (ROOT / row['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == row['sha256']
        replay = json.loads(raw)
        records.append(dict(id=row['id'], moves=[f['move'] for f in replay['frames'][1:]],
            teams=[(replay[s + 'PlayerId'], replay[s + 'Version']) for s in ('white', 'black')],
            createdAt=replay['createdAt']))
    splits = split_records(records, {r['id']: r['split'] for r in old['games']}, seed)
    rows = [dict(**r, path=items[r['id']]['path'], sha256=items[r['id']]['sha256']) for r in splits]
    return dict(seed=seed, games=rows, outcomesUsed=False,
        groups={s: len({r['group'] for r in rows if r['split'] == s}) for s in ('train', 'validation', 'test')},
        counts={s: sum(r['split'] == s for r in rows) for s in sorted({r['split'] for r in rows})},
        oldInventorySha256=hashlib.sha256(old_inventory_path.read_bytes()).hexdigest(),
        freshManifestSha256=hashlib.sha256((fresh_folder / 'manifest.json').read_bytes()).hexdigest())
