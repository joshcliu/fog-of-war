"""Freeze a grouped historical corpus before any model is fitted.

Only metadata and already-closed replays are read. Outcomes do not select the
eligible normal-clock games. The emitted manifest, including exclusions, is
immutable; a later exporter must verify every source hash again.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    'timing': 'results/sketch5-misty-time-allocation-2026-11-04-v2',
    'guards': 'results/sketch5-misty-early-guard-screens-2026-11-03-v1',
    'opponents': 'results/sketch5-misty-v1-opponents-2026-11-03-v1',
}
HELD_OUT_FAMILY = 'opponents'
SALT = 'private-move-prior-v1-83910000'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def grouped_split(records):
    """Connected components prevent seed and duplicate-transcript leakage."""
    parent = list(range(len(records)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, row in enumerate(records):
        for key in [('seed', row['seed']), ('transcript', row['transcriptSha256'])]:
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    groups = defaultdict(list)
    for i, row in enumerate(records):
        groups[find(i)].append(row)
    assigned = []
    for group in groups.values():
        identifier = digest(sorted(r['id'] for r in group))
        slot = int(digest([SALT, identifier])[:16], 16) % 100
        split = ('test-family' if any(r['family'] == HELD_OUT_FAMILY for r in group) else
                 'train' if slot < 70 else 'validation' if slot < 85 else 'test-group')
        assigned.extend(dict(row, group=identifier, split=split) for row in group)
    return sorted(assigned, key=lambda r: r['id'])


def inventory():
    records, excluded, evidence = [], [], {}
    for family, relative in SOURCES.items():
        folder = ROOT / relative
        progress_path = folder / 'progress.json'
        progress = read(progress_path)
        if not progress['status'].startswith('complete'):
            raise ValueError(f'Historical source is not complete: {relative}')
        evidence[str(progress_path.relative_to(ROOT))] = sha(progress_path)
        summaries = sorted(folder.glob('matches/*/game/summary.json'))
        if not summaries:
            raise ValueError(f'Missing source games: {relative}')
        for path in summaries:
            games = read(path)['games']
            if len(games) != 1:
                raise ValueError('Expected one historical game per folder')
            summary = games[0]; directory = path.parent
            stem = f"{summary['seed']}-{summary['color']}"
            replay_path = directory / summary.get('replay', stem + '.json')
            audit_path = directory / 'audit.json'
            replay, audit = read(replay_path), read(audit_path)
            identifier = str(directory.relative_to(ROOT))
            for source in (path, replay_path, audit_path):
                evidence[str(source.relative_to(ROOT))] = sha(source)
            if not audit['passed'] or summary.get('failure') or replay['result'] == '*':
                raise ValueError(f'Failed or incomplete historical game: {identifier}')
            if replay['timeControl'] != dict(baseSeconds=180., incrementSeconds=2.):
                excluded.append(dict(id=identifier, reason='Not the declared180+2 clock'))
                continue
            if replay['reason'] in ('Maximum plies reached', 'Max plies', 'Ply limit reached',
                                    'Move limit reached'):
                excluded.append(dict(id=identifier, reason='Artificially shortened game'))
                continue
            if replay['reason'] not in ('King capturable', 'Threefold repetition', 'Fifty-move rule',
                                        'No legal moves', '50-move rule'):
                raise ValueError(f'Unreviewed historical terminal reason: {replay["reason"]}')
            frames = replay['frames']
            if [f['ply'] for f in frames] != list(range(len(frames))):
                raise ValueError('Missing historical frames')
            moves = [f['move'] for f in frames[1:]]
            if any(not isinstance(m, str) for m in moves):
                raise ValueError('Missing recorded move')
            records.append(dict(id=identifier, family=family, seed=summary['seed'],
                candidateColor=summary['color'], host='Sketch5 Linux',
                replay=str(replay_path.relative_to(ROOT)), replaySha256=sha(replay_path),
                audit=str(audit_path.relative_to(ROOT)), auditSha256=sha(audit_path),
                white=replay['white'], black=replay['black'], plies=len(moves),
                transcriptSha256=digest(moves)))
    records = grouped_split(records)
    if len(records) < 100 or sum(r['plies'] for r in records) < 5000:
        raise ValueError('Insufficient historical corpus for the declared design')
    tests = {r['group'] for r in records if r['split'].startswith('test')}
    if len(tests) < 20:
        raise ValueError('Fewer than20independent test groups')
    return dict(createdAt=datetime.now(timezone.utc).isoformat(), sourceSha256=sha(__file__),
        sources=SOURCES, heldOutFamily=HELD_OUT_FAMILY, splitSalt=SALT, games=records,
        exclusions=excluded, sourceHashes=evidence, completeGames=len(records),
        decisions=sum(r['plies'] for r in records), groups=len({r['group'] for r in records}),
        splitGames=dict(Counter(r['split'] for r in records)),
        splitGroups={s:len({r['group'] for r in records if r['split']==s})
                     for s in ('train', 'validation', 'test-group', 'test-family')},
        strengthEvidence=False, learnedModelFitted=False,
        limitations=['Historical experiment-family holdout is not a wholly unseen architecture.',
                    'These past runs predate some current correctness repairs.',
                    'Both players and all decision sources are included; this learns behavior, not optimal play.',
                    'Scores and game outcomes did not select eligibility or split membership.'])


def main():
    p = argparse.ArgumentParser(); p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(); report = inventory()
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps({k:report[k] for k in ('completeGames','decisions','groups','splitGames','splitGroups')}))


if __name__ == '__main__':
    main()
