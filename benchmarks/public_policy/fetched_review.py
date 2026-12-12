"""Passive independent review of fetched, completed public-policy qualification."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.public_policy.foundation_review import audit_actor


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); args = ap.parse_args()
    plan = read(args.plan); out = ROOT/plan['output']; inventory = read(out/'inventory.json')
    terminal = read(out/'terminal.json'); progress = read(out/'progress.json')
    assert not terminal['failed'] and terminal['provenancePassed'] and terminal['seconds'] < plan['wallSeconds']
    assert progress['status'] == 'completed' and read(out/'protocol.json') == plan
    pins = plan['hashes']; assert read(out/'inputs-before.json') == read(out/'inputs-after.json') == pins
    assert all(sha(ROOT/p) == h for p,h in pins.items())
    job = read(ROOT/'results/remote-jobs'/plan['id']/'state.json')
    assert job['status'] == 'completed' and job['exitCode'] == 0
    hw = read(out/'hardware.json'); lanes = hw['lanes']
    assert hw['gpus'] == 0 and len(lanes) <= 8 and len({c for lane in lanes for c in lane}) == 4*len(lanes)
    assert {a['lane'] for a in progress['attempts']} == set(range(len(lanes)))
    assert all(a['returncode'] == 0 and a['seconds'] < 300 and a['maximumSampledRssBytes'] <= 2*1024**3
               for a in progress['attempts'])
    collection = read(ROOT/plan['corpus']/'plan.json'); top = {t['id']: t for t in collection['teams']}
    parents = {g['id']: g['id'] for g in inventory['games']}; sequences = {}; encounters = defaultdict(list)
    originals = {}; expected = {}
    def find(k):
        while parents[k] != k: k = parents[k]
        return k
    def union(a, b):
        a, b = find(a), find(b)
        parents[max(a,b)] = min(a,b)
    for game in inventory['games']:
        raw = read(ROOT/game['path']); originals[game['id']] = raw
        moves = tuple(f['move'] for f in raw['frames'][1:])
        for key in [('full', moves)] + ([('prefix', moves[:24])] if len(moves) >= 24 else []):
            if key in sequences: union(game['id'], sequences[key])
            else: sequences[key] = game['id']
        teams = tuple(sorted((raw[s+'PlayerId'], raw[s+'Version']) for s in ('white', 'black')))
        encounters[teams].append((datetime.fromisoformat(raw['createdAt']).timestamp(), game['id']))
        assert game['teachers'] == [s for s in ('white', 'black') if top[raw[s+'PlayerId']]['rank'] <= 5]
        for side in ('white', 'black'):
            assert top[raw[side+'PlayerId']]['activeVersion'] == raw[side+'Version']
    links = 0
    for items in encounters.values():
        items.sort()
        for (t,a),(u,b) in zip(items,items[1:]):
            if u-t <= 1800: union(a,b); links += 1
    split_groups = defaultdict(set); files = {}; total = Counter(); distributions = defaultdict(Counter); controls = []
    for game in inventory['games']:
        group = find(game['id']); bucket = int(hashlib.sha256(f"{plan['splitSeed']}:{group}".encode()).hexdigest()[:8],16)%10
        split = 'train' if bucket < 6 else 'validation' if bucket < 8 else 'test'
        assert (game['group'],game['split']) == (group,split)
        if game['teachers']: split_groups[split].add(group)
        expected[game['id']] = game
    for lane, cpus in enumerate(lanes):
        receipt = read(out/f'lane-{lane}/receipt.json')
        assert receipt['passed'] and receipt['affinity'] == sorted(cpus)
        assert [r['id'] for r in receipt['games']] == [g['id'] for g in inventory['games'][lane::len(lanes)]]
        for row in receipt['games']:
            game = expected[row['id']]; raw = originals[row['id']]
            total['games'] += 1; total['auditedDecisions'] += game['plies']; controls += [dict(game=game['id'], **c) for c in row['controls']]
            if not game['teachers']: assert row['export'] is None; continue
            export = row['export']; path = ROOT/export['path']; assert path.parent == out/f'lane-{lane}'
            assert sha(path) == export['sha256']; files[export['path']] = export['sha256']
            samples = [json.loads(s) for s in path.read_text().splitlines()]; assert len(samples) == export['rows']
            assert all(set(s) == {'metadata','features','target'} for s in samples)
            assert {s['metadata']['side'] for s in samples} == set(game['teachers'])
            total['teacherGames'] += 1; total['teacherRows'] += len(samples)
            for side in game['teachers']:
                actor = [s for s in samples if s['metadata']['side'] == side]
                assert all(s['metadata'] == dict(game=game['id'],group=game['group'],split=game['split'],
                    teacher=game['teamIds'][side],side=side) for s in actor)
                checked = audit_actor(raw, side, [{k:s[k] for k in ('features','target')} for s in actor])
                assert checked == row['audit'][side]
                distributions[(game['split'],game['teamIds'][side],side)].update(checked)
    assert total == dict(games=1910,auditedDecisions=186596,teacherGames=778,teacherRows=44756)
    assert len(files) == 778 and set(files) == {str(p.relative_to(ROOT)) for p in out.glob('lane-*/*.jsonl')}
    assert links == inventory['temporalLinks']
    counts = {s:len(g) for s,g in split_groups.items()}; assert counts == inventory['groups']
    assert all(counts[s] >= n for s,n in plan['minimumGroups'].items())
    summary = read(out/'summary.json'); assert summary['passed'] and summary['privacyControls'] == controls
    contracts = read(out/'contracts.json'); assert contracts['passed'] and len(contracts['fixtures']) == 8
    # Exact declared first-16 controls, without accepting extra/missing streams.
    first = [g for g in inventory['games'] if g['teachers']][:16]
    control_expected = {(g['id'],s) for g in first for s in g['teachers']}
    assert {(c['game'],c['side']) for c in controls} == control_expected and len(controls) == len(control_expected)
    assert all(c['hiddenFieldInvariant'] and c['prefixes'] == 3 and len(c['rejected']) == 5 for c in controls)
    report = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), plan=str(args.plan),
        planSha256=sha(args.plan), readerSha256=sha(Path(__file__)), totals=dict(total),
        splitGroups=counts, splitRows=summary['splitRows'], localPins=len(pins), remotePins=len(pins),
        independentlyRecheckedTeacherRows=total['teacherRows'], exportHashes=files,
        distributions=[dict(split=s,teacher=t,side=c,**v) for (s,t,c),v in sorted(distributions.items())],
        privacyStreams=len(controls), negativeControls=5*len(controls), syntheticFixtures=8,
        seconds=terminal['seconds'], workers=len(lanes), modelTrained=False, strengthEvidence=False)
    with args.output.open('x') as f: json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('exportHashes','distributions')},indent=2))


if __name__ == '__main__': main()
