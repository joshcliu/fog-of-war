"""Audit a closed public collection and freeze unused evaluation families."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.freeze import build
from benchmarks.joint_belief.learning_data import read, save, sha


def audit(folder):
    progress = read(folder / 'progress.json')
    assert progress['status'] == 'completed'
    plan, manifest, selection = [read(folder / (x + '.json')) for x in ('plan', 'manifest', 'selection')]
    assert sha(folder / 'plan.json') == manifest['planSha256']
    assert sha(folder / 'selection.json') == manifest['selectionSha256']
    assert sha(folder / 'leaderboard.json') == plan['leaderboardSha256']
    assert sha(ROOT / plan['collector']) == plan['collectorSha256']
    ranked = sorted((x for x in read(folder / 'leaderboard.json')['players']
                     if isinstance(x.get('rating'), (int, float))), key=lambda x: -x['rating'])[:20]
    assert [(x['id'], x['activeVersion']) for x in ranked] == [(x['id'], x['activeVersion']) for x in plan['teams']]
    teams = {x['id']: x['activeVersion'] for x in ranked}
    def eligible(row):
        return all(row[s+'PlayerId'] in teams and row[s+'Version'] == teams[row[s+'PlayerId']]
                   for s in ('white', 'black'))
    selected = {}
    for index in range(selection['pages']):
        page = read(folder / 'pages' / f'{index:04d}.json')
        assert page['sort'] == 'played' and page['order'] == 'desc'
        for row in page['games']:
            if eligible(row) and len(selected) < plan['maximumGames']:
                selected[row['id']] = row
    assert list(selected.values()) == selection['games']
    assert [g['id'] for g in manifest['games']] == list(selected)
    requests = [json.loads(line) for line in (folder / 'requests.jsonl').read_text().splitlines()]
    times = [datetime.fromisoformat(x['at']).timestamp() for x in requests]
    minimum_gap = min(b-a for a, b in zip(times, times[1:]))
    assert minimum_gap >= 1.0
    successful = {}
    previous = None
    for row in requests:
        url = urlparse(row['url'])
        assert url.scheme == 'https' and url.netloc == '6s890.lids.mit.edu'
        assert url.path == '/api/games' or re.fullmatch('/api/games/[A-Za-z0-9_-]+', url.path)
        if url.path != '/api/games':
            assert url.path.rsplit('/', 1)[-1] in selected
        if previous and previous['url'] == row['url']:
            assert previous.get('status') != 200 and row['attempt'] == previous['attempt']+1
        else:
            assert row['attempt'] == 1
        assert 1 <= row['attempt'] <= 5
        if row.get('status') == 200:
            successful.setdefault(row['url'], set()).add(row['sha256'])
        previous = row
    reused = downloaded = 0
    for row in manifest['games']:
        assert eligible(row)
        path = ROOT / row['path']
        assert path.is_relative_to(folder)
        assert sha(path) == row['sha256'] and path.stat().st_size == row['bytes']
        replay = read(path)
        assert replay['id'] == row['id'] and eligible(replay)
        assert len(replay['frames']) == row['plies']+1
        for s in ('white', 'black'):
            for key in ('PlayerId', 'Version'):
                assert replay[s+key] == row[s+key] == selected[row['id']][s+key]
        if row['source'].startswith('https://'):
            assert row['sha256'] in successful[row['source']]
            downloaded += 1
        else:
            source = ROOT / row['source']
            assert any(source.is_relative_to(ROOT / parent) for parent in plan['cacheRoots'])
            assert sha(source) == row['sha256']
            reused += 1
    assert downloaded == progress['downloaded'] and reused == progress['reused']
    assert downloaded+reused == progress['completed'] == len(selected)
    return dict(passed=True, games=len(selected), downloaded=downloaded, reused=reused,
                requests=len(requests), requestErrors=sum(r.get('status') != 200 for r in requests),
                minimumRequestStartGapSeconds=minimum_gap, bothTop20=True, activeVersionsOnly=True,
                allReplayAndCacheHashesVerified=True, fullyRulesAudited=False, privateEndpoints=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    try:
        with compute_slot(plan['id']):
            for path, expected in plan['hashes'].items():
                assert sha(ROOT / path) == expected, path
            collection = audit(ROOT / plan['collection'])
            save(output / 'collection-review.json', collection)
            inventory = build(ROOT / plan['oldInventory'], ROOT / plan['collection'], plan['splitSeed'])
            old = read(ROOT / plan['oldInventory'])
            assert {r['id'] for r in inventory['games'] if r['split']=='train'} == {r['id'] for r in old['games'] if r['split']=='train'}
            post_groups = {}
            for split in ('validation', 'test'):
                groups = set()
                for row in inventory['games']:
                    if row['split'] != split:
                        continue
                    replay = read(ROOT / row['path'])
                    if any('?' in frame['white' if frame['ply']%2==0 else 'black']
                           for frame in replay['frames'][24:-1]):
                        groups.add(row['group'])
                post_groups[split] = len(groups)
            inventory['postOpeningGroups'] = post_groups
            inventory['admitted'] = all(n >= plan['minimumPostOpeningGroups'] for n in post_groups.values())
            save(output / 'inventory.json', inventory)
            for path, expected in plan['hashes'].items():
                assert sha(ROOT / path) == expected, path
            save(output / 'review.json', dict(passed=True, admitted=inventory['admitted'],
                collection=collection, counts=inventory['counts'], groups=inventory['groups'],
                postOpeningGroups=post_groups, originalTrainingIDsUnchanged=True,
                outcomesUsedForSelection=False, modelTrained=False, defaultChanged=False))
            print(json.dumps(dict(counts=inventory['counts'],groups=inventory['groups'],
                                  postOpeningGroups=post_groups,admitted=inventory['admitted']),indent=2))
    except BaseException as error:
        save(output / 'failure.json',dict(error=repr(error)))
        raise


if __name__ == '__main__':
    main()
