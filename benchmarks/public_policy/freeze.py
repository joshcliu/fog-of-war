"""Outcome-blind public teacher inventory and fixed group assignment."""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def build(folder, seed):
    plan = json.loads((folder / 'plan.json').read_text())
    manifest = json.loads((folder / 'manifest.json').read_text())
    teams = {t['id']: t for t in plan['teams']}
    assert len(teams) == 20
    parents = {g['id']: g['id'] for g in manifest['games']}

    def find(x):
        while parents[x] != x:
            parents[x] = parents[parents[x]]; x = parents[x]
        return x

    def join(a, b):
        a, b = find(a), find(b)
        if a != b: parents[max(a, b)] = min(a, b)

    seen = {}; matchups = defaultdict(list); games = []
    for item in manifest['games']:
        path = ROOT / item['path']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256']
        raw = json.loads(path.read_text()); identity = raw['id']; assert identity == item['id']
        kinds = []
        for side in ('white', 'black'):
            team = raw[side+'PlayerId']; version = raw[side+'Version']
            assert team in teams and version == teams[team]['activeVersion']
            kinds.append((team, version))
        moves = tuple(frame['move'] for frame in raw['frames'][1:])
        keys = [('full', moves)] + ([('prefix24', moves[:24])] if len(moves) >= 24 else [])
        for key in keys:
            if key in seen: join(identity, seen[key])
            else: seen[key] = identity
        matchups[tuple(sorted(kinds))].append((datetime.fromisoformat(raw['createdAt']).timestamp(), identity))
        sides = [side for side, (team, _) in zip(('white', 'black'), kinds) if teams[team]['rank'] <= 5]
        games.append(dict(id=identity, path=item['path'], sha256=item['sha256'], teachers=sides,
                          teamIds=dict(zip(('white', 'black'), (t for t, _ in kinds))),
                          createdAt=raw['createdAt'], plies=len(moves)))
    temporal_links = 0
    for entries in matchups.values():
        entries.sort()
        for (ta, a), (tb, b) in zip(entries, entries[1:]):
            if tb - ta <= 1800:
                join(a, b); temporal_links += 1
    for game in games:
        group = find(game['id'])
        bucket = int(hashlib.sha256(f'{seed}:{group}'.encode()).hexdigest()[:8], 16) % 10
        game.update(group=group, split='train' if bucket < 6 else 'validation' if bucket < 8 else 'test')
    counts = {s: len({g['group'] for g in games if g['teachers'] and g['split'] == s})
              for s in ('train', 'validation', 'test')}
    return dict(games=sorted(games, key=lambda g:g['id']), groups=counts,
                temporalLinks=temporal_links, teachers=[t for t in plan['teams'] if t['rank'] <= 5],
                seed=seed, outcomesUsed=False, teacherGames=sum(bool(g['teachers']) for g in games))
