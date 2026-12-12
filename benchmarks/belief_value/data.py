"""Sealed-corpus grouping and strictly private model records.

Full trajectories are used only for leakage grouping. The feature path reads
private wire observations and independently audited private belief telemetry.
"""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPLITS = ('train', 'validation', 'test')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024*1024), b''): digest.update(chunk)
    return digest.hexdigest()


def save(path, value):
    with Path(path).open('x') as handle:
        json.dump(value, handle, allow_nan=False); handle.write('\n')


def groups(games):
    """Union whole nominal families, including censored games, without labels."""
    parent = {g['family']: g['family'] for g in games}
    def find(x):
        while x != parent[x]:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    seen = {}; links = []
    for game in games:
        moves = tuple(game['moves']); keys = [('full', moves)]
        if len(moves) >= 24: keys.append(('prefix24', moves[:24]))
        for key in keys:
            if key in seen:
                other = seen[key]; a, b = find(game['family']), find(other['family'])
                if a != b:
                    parent[max(a, b)] = min(a, b)
                    links.append(dict(a=game['id'], b=other['id'], kind=key[0]))
            else: seen[key] = game
    bygroup = defaultdict(list)
    for game in games: bygroup[find(game['family'])].append(game)
    result = {}; merged = []
    for group, members in sorted(bygroup.items()):
        splits = {g['split'] for g in members}
        split = next(iter(splits)) if len(splits) == 1 else 'train'
        for game in members: result[game['id']] = dict(group=group, split=split)
        families = sorted({g['family'] for g in members})
        if len(families) > 1:
            merged.append(dict(group=group, families=families, originalSplits=sorted(splits), split=split))
    return result, dict(links=links, merged=merged,
                        groups={s:len({x['group'] for x in result.values() if x['split']==s}) for s in SPLITS})


def freeze(corpus_plan_path, review_path, output):
    """Passive completed-input freeze. Does not fit or launch anything."""
    plan = read(corpus_plan_path); corpus = ROOT/plan['output']; review = read(review_path)
    assert review['passed'] and review['studyPassed'] and not review['partial']
    assert review['study'] == plan['id'] and review['parentGames'] == 384 and not review['failures']
    terminal = read(corpus/'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    assert read(corpus/'inputs-before.json') == read(corpus/'inputs-after.json')
    files = {str(Path(p).resolve().relative_to(ROOT)): sha(p) for p in (corpus_plan_path, review_path)}
    for path in sorted(corpus.rglob('*')):
        if path.is_file():
            assert not path.is_symlink(); files[str(path.relative_to(ROOT))] = sha(path)
    games = []
    for spec in plan['parents']:
        folder = corpus/('parents-'+spec['id']); execution = read(folder/'execution.json')
        assert execution['ok'] and execution['spec'] == spec
        replay = read(folder/'replay.json'); summary = read(folder/'summary.json')
        # Move tuples never become features. Result is omitted from inventory.
        games.append(dict(id=spec['id'], family=spec['family'], split=spec['split'],
            folder=str(folder.relative_to(ROOT)), white=spec['white'], opponent=spec['opponent'],
            censored=summary['censored'], moves=[f['move'] for f in replay['frames'][1:]]))
    assignment, grouping = groups(games)
    for g in games:
        g['nominalSplit'] = g['split']; g.update(assignment[g['id']]); del g['moves']
    result = dict(corpus=plan['id'], files=files, games=games, grouping=grouping,
                  labelsInspectedForSelection=False, complete=True)
    save(output, result); return result


def private_turns(folder, side, opponent, minimum, maximum):
    from benchmarks.belief_value.features import ALPHABET, advance_memory
    private = [json.loads(s) for s in (folder/(side+'-belief.jsonl')).read_text().splitlines()]
    metrics = [json.loads(s) for s in (folder/(side+'-metrics.jsonl')).read_text().splitlines()]
    assert len(private) == len(metrics)
    # Wire clock and private prefixes are checked independently of telemetry.
    replay = read(folder/'replay.json'); decisions = []; observations = []; clock = None
    for event in replay['protocol']['events']:
        if event['side'] != side: continue
        text = event['text']
        if event['direction'] == 'input':
            if len(text) == 64 and set(text) <= set(ALPHABET): observations.append(text)
            else:
                try: clock = float(text)
                except ValueError: pass
        elif event['direction'] == 'output' and text.startswith('move '):
            decisions.append(dict(ply=event['ply'], action=text[5:], clock=clock, observations=list(observations)))
    assert len(private) == len(decisions)
    memory, last, count = '?'*64, [-1]*64, 0
    for record, metric, wire in zip(private, metrics, decisions):
        ply = record['ply']; inputs = record['privateInputs']
        assert wire['ply'] == metric['ply'] == ply
        assert record['selected'] == metric['move'] == wire['action']
        assert inputs == wire['observations'][count:]
        assert abs(wire['clock']-metric['inputClockSeconds']) < 2e-6
        memory, last = advance_memory(memory, last, inputs, count); count += len(inputs)
        assert count == ply+1 and record['observation'] == wire['observations'][-1]
        if not minimum <= ply <= maximum: continue
        raw = record['rawSearch']
        yield dict(side=side, view=record['observation'], memory=memory,
            ages=[ply-p if p >= 0 else ply+1 for p in last], clock=wire['clock'], ply=ply,
            opponentPolicy=opponent, searchValue=raw['value'] if raw else None,
            worldCount=record['population'], complete=record['enumerationComplete'],
            truncated=bool(metric['truncated']), roots=len(record['searchedBoards']),
            policy=raw['policy'] if raw else {}, legal=record['legal'], boards=record['boards'])


def export(plan, output):
    from benchmarks.belief_value.features import encode
    inv = read(ROOT/plan['inventory'])
    assert all(sha(ROOT/name) == digest for name, digest in inv['files'].items())
    rows = {s:[] for s in SPLITS}; omitted = []; empty = []
    for game in inv['games']:
        if game['censored']:
            omitted.append(game['id']); continue
        folder = ROOT/game['folder']; result = read(folder/'summary.json')['result']
        assert result in ('1-0', '0-1', '1/2-1/2')
        kinds = {'white': 'v5' if game['white'] else game['opponent'],
                 'black': game['opponent'] if game['white'] else 'v5'}
        for side in kinds:
            if kinds[side] != 'v5': continue
            opponent = kinds['black' if side == 'white' else 'white']; trajectory = game['id']+':'+side
            before = len(rows[game['split']])
            for feature in private_turns(folder, side, opponent, *plan['eligiblePlies']):
                encode(feature)  # Validation only; no model inference.
                target = .5 if result == '1/2-1/2' else float((result == '1-0') == (side == 'white'))
                rows[game['split']].append(dict(id=trajectory+':'+str(feature['ply']), game=game['id'],
                    trajectory=trajectory, group=game['group'], split=game['split'], features=feature, label=target))
            if len(rows[game['split']]) == before: empty.append(trajectory)
    counts = {s:len({r['group'] for r in rows[s]}) for s in SPLITS}
    for split, minimum in zip(SPLITS, (80, 24, 24)): assert counts[split] >= minimum, (split, counts)
    for i, split in enumerate(SPLITS):
        a = {r['group'] for r in rows[split]}
        for other in SPLITS[i+1:]: assert a.isdisjoint({r['group'] for r in rows[other]})
        save(output/(split+'.json'), rows[split])
    report = dict(passed=True, rows={s:len(rows[s]) for s in SPLITS}, groups=counts,
        censoredGamesExcluded=omitted, noEligibleTurns=empty, grouping=inv['grouping'],
        inventorySha256=sha(ROOT/plan['inventory']),
        files={s+'.json':sha(output/(s+'.json')) for s in SPLITS},
        featuresPrivateOnly=True, outcomeIsRecordedPolicyTarget=True)
    save(output/'export.json', report); return report


def weights(rows):
    turns = Counter(r['trajectory'] for r in rows)
    perspectives = defaultdict(set); games = defaultdict(set)
    for r in rows: perspectives[r['game']].add(r['trajectory']); games[r['group']].add(r['game'])
    return [len(rows)/(len(games)*len(games[r['group']])*len(perspectives[r['game']])*turns[r['trajectory']])
            for r in rows]


def aggregate(rows, terms):
    trajectories = defaultdict(list); bygame = defaultdict(list); bygroup = defaultdict(list)
    metadata = {}
    for row, term in zip(rows, terms):
        trajectories[row['trajectory']].append(float(term)); metadata[row['trajectory']] = row
    for trajectory, values in trajectories.items():
        row = metadata[trajectory]; bygame[(row['group'], row['game'])].append(sum(values)/len(values))
    for (group, _), values in bygame.items(): bygroup[group].append(sum(values)/len(values))
    return {g:sum(v)/len(v) for g,v in bygroup.items()}


def contracts():
    # Leakage unions include transitive family links and force mixed splits to train.
    sample = [dict(id='a', family='a', split='test', moves=list(range(30))),
              dict(id='b', family='b', split='validation', moves=list(range(24))+[99]),
              dict(id='b2', family='b', split='validation', moves=[5]),
              dict(id='c', family='c', split='train', moves=[5]),
              dict(id='d', family='d', split='test', moves=[6])]
    assignments, _ = groups(sample)
    assert all(assignments[k] == dict(group='a', split='train') for k in ('a','b','b2','c'))
    assert assignments['d'] == dict(group='d', split='test')
    rows = [dict(group='a', game='a1', trajectory=t) for t in ('a1w','a1w','a1b')]
    rows += [dict(group='a', game='a2', trajectory='a2w'), dict(group='b', game='b1', trajectory='b1w')]
    w = weights(rows); assert abs(sum(w[:4])-w[4]) < 1e-12
    assert abs(w[0]+w[1]-w[2]) < 1e-12
    assert aggregate(rows, [0,0,1,1,0]) == dict(a=.75, b=0.)
    return dict(passed=True, familyAndTrajectoryLeakageUnion=True, equalHierarchicalWeights=True)
