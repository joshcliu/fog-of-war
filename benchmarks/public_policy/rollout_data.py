"""Outcome-blind grouping for the restricted private-policy study."""
from collections import Counter, defaultdict
import hashlib
from benchmarks.public_policy.learning_data import read, sha
from benchmarks.history_particles.surrogate_data import parse_timestamp


def select(root, plan):
    manifest = read(root/plan['cache']/'manifest.json'); cached = read(root/plan['cache']/'plan.json')
    teams = {t['id'] for t in cached['teams']}; assert len(teams) == 20 and manifest['bothTop20']
    parent = {g['id']:g['id'] for g in manifest['games']}; records = {}; seen = {}; pairs = defaultdict(list)
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def join(a, b):
        a, b = find(a), find(b)
        if a != b: parent[max(a,b)] = min(a,b)
    for game in manifest['games']:
        assert sha(root/game['path']) == game['sha256']; raw = read(root/game['path']); identity = game['id']
        assert raw['id'] == identity and all(raw[s+'PlayerId'] in teams for s in ('white','black'))
        moves = tuple(f['move'] for f in raw['frames'][1:])
        for key in [('full', moves)] + ([('prefix24', moves[:24])] if len(moves) >= 24 else []):
            if key in seen: join(identity, seen[key])
            else: seen[key] = identity
        pair = tuple(sorted((raw[s+'PlayerId'], raw[s+'Version']) for s in ('white','black')))
        pairs[pair].append((parse_timestamp(raw['createdAt']), identity)); records[identity] = (game, raw, moves, pair)
    for values in pairs.values():
        values.sort()
        for (a,i),(b,j) in zip(values, values[1:]):
            if b-a <= 1800: join(i,j)
    consumed = {g['id'] for g in read(root/plan['consumedSelection'])['selected']}
    blocked = {find(i) for i in consumed if i in parent}; groups = defaultdict(list)
    for i,(_,_,moves,_) in records.items():
        if len(moves) >= plan['minimumPlies'] and find(i) not in blocked: groups[find(i)].append(i)
    rank = lambda x: hashlib.sha256(f"{plan['selectionSeed']}:{x}".encode()).hexdigest()
    chosen = []; counts = Counter(); need = sum(plan['splitGames'].values())
    for family in sorted(groups, key=rank):
        identity = min(groups[family], key=rank); game, raw, _, pair = records[identity]
        if counts[pair] >= 8: continue
        counts[pair] += 1; chosen.append(dict(id=identity, path=game['path'], sha256=game['sha256'], family=family, pair=pair))
        if len(chosen) == need: break
    assert len(chosen) == need, dict(eligibleFamilies=len(groups), chosen=len(chosen), required=need)
    cursor = 0
    for split, n in plan['splitGames'].items():
        for game in chosen[cursor:cursor+n]: game['split'] = split
        cursor += n
    assert len({g['family'] for g in chosen}) == need
    return dict(selected=chosen, eligibleFamilies=len(groups), excludedConsumedFamilies=len(blocked),
                minimumPlies=plan['minimumPlies'], hashesChecked=len(records), bothTop20=True,
                familyGrouping='full/prefix24 overlap plus30min adjacent versioned matchup', outcomesUsed=False,
                scope='New grouped policy split excludes earlier teacher and history-study families; other archive analysis is not unseen.')
