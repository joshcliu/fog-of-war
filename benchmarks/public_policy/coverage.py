"""Passive, outcome-blind census of the sealed public top-20 corpus."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    target = ROOT / plan['output']
    assert not target.exists()
    assert all(digest(ROOT / name) == value for name, value in plan['inputs'].items())
    folder = ROOT / plan['corpus']
    manifest = json.loads((folder / 'manifest.json').read_text())
    snapshot = json.loads((folder / 'plan.json').read_text())
    teams = {t['id']: t for t in snapshot['teams']}
    games = manifest['games']
    assert len(games) == 1910 and len(teams) == 20
    parent = {g['id']: g['id'] for g in games}

    def find(identity):
        while parent[identity] != identity:
            parent[identity] = parent[parent[identity]]
            identity = parent[identity]
        return identity

    teachers = {k: dict(games=0, sides=Counter(), decisions=0, phases=Counter(),
                       opponents=Counter()) for k in teams}
    seen = {}; full = Counter(); prefix24 = Counter(); matchups = Counter()
    private = defaultdict(Counter); dates = []; plies = 0; replay_hashes = {}
    for item in games:
        path = ROOT / item['path']
        replay_hashes[item['path']] = digest(path)
        assert replay_hashes[item['path']] == item['sha256']
        replay = json.loads(path.read_text())
        identity = replay['id']; assert identity == item['id']
        ids = [replay[side + 'PlayerId'] for side in ('white', 'black')]
        versions = [replay[side + 'Version'] for side in ('white', 'black')]
        assert all(k in teams and versions[i] == teams[k]['activeVersion']
                   for i, k in enumerate(ids))
        frames = replay['frames']; moves = tuple(frame['move'] for frame in frames[1:])
        dates.append(replay['createdAt']); plies += len(moves)
        matchup = tuple(sorted(zip(ids, versions)))
        matchups[matchup] += 1; full[moves] += 1
        keys = [('full', moves)]
        if len(moves) >= 24:
            prefix24[moves[:24]] += 1; keys.append(('prefix24', moves[:24]))
        for key in keys:
            if key in seen:
                a, b = find(identity), find(seen[key])
                if a != b: parent[max(a, b)] = min(a, b)
            else:
                seen[key] = identity
        histories = [hashlib.sha256(side.encode()) for side in ('white', 'black')]
        for i, side in enumerate(('white', 'black')):
            teacher = teachers[ids[i]]; teacher['games'] += 1
            teacher['sides'][side] += 1; teacher['opponents'][ids[1-i]] += 1
        # Every frame supplies that player's observation, including after its
        # own move. Append only the actor's own chosen moves to its history.
        for ply, frame in enumerate(frames):
            assert frame['ply'] == ply
            for i, side in enumerate(('white', 'black')):
                view = frame[side]
                assert len(view) == 64 and set(view) <= set('?-PNBRQKpnbrqk')
                histories[i].update(b'O' + view.encode())
            if ply == len(moves): break
            actor = ply % 2; action = moves[ply]
            teacher = teachers[ids[actor]]; teacher['decisions'] += 1
            teacher['phases']['early' if ply < 40 else 'middle' if ply < 80 else 'late'] += 1
            if 4 <= ply <= 200:
                private[(actor, ply, histories[actor].hexdigest())][action] += 1
            histories[actor].update(b'A' + action.encode() + b'\0')
    groups = Counter(find(identity) for identity in parent)
    assert plies == 186596 and sum(t['decisions'] for t in teachers.values()) == plies
    report = dict(
        completedAt=datetime.now(timezone.utc).isoformat(), planSha256=digest(args.plan),
        inputs=plan['inputs'], replayHashes=replay_hashes,
        games=len(games), plies=plies, dateSpan=[min(dates), max(dates)],
        teams=[dict(teams[k], **teachers[k]) for k in sorted(teams, key=lambda k: teams[k]['rank'])],
        unorderedMatchups=len(matchups), matchupGameCounts=sorted(matchups.values()),
        uniqueFullTrajectories=len(full), duplicateFullGames=sum(n-1 for n in full.values()),
        uniqueFirst24Prefixes=len(prefix24), sharedPrefixGroups=sum(n>1 for n in prefix24.values()),
        trajectoryAndPrefixGroups=len(groups), largestGroups=sorted(groups.values(), reverse=True)[:20],
        privateDecisionRows=sum(sum(v.values()) for v in private.values()),
        distinctPrivatePrefixes=len(private),
        repeatedPrivatePrefixes=sum(sum(v.values())>1 for v in private.values()),
        prefixesWithDifferentNextMoves=sum(len(v)>1 for v in private.values()),
        outcomeFieldsUsed=False, trueBoardsUsed=False, modelExported=False,
        interpretation='Prefix coincidences omit clocks and internal search state; they do not prove randomization. '
                       'Grouping is an availability census, not a frozen training split or independent-family guarantee.')
    with target.open('x') as handle:
        json.dump(report, handle, indent=2); handle.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in
                      ('replayHashes','inputs','teams','matchupGameCounts')}, indent=2))


if __name__ == '__main__':
    main()
