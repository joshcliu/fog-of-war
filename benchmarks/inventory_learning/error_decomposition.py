"""Describe errors in sealed belief samples; no new inference or model selection."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read, sha, comparison

TYPES = ('empty', 'pawn', 'knight', 'bishop', 'rook', 'queen', 'king')


def save(path, value):
    with Path(path).open('x') as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write('\n')


def decompose(p, target, hidden):
    assert p.shape == (64, 7) and target.shape == hidden.shape == (64,)
    assert np.isfinite(p).all() and (p >= 0).all() and np.allclose(p.sum(-1), 1)
    assert hidden.dtype == bool and hidden.any()
    errors = (p - np.eye(7)[target]) ** 2
    total = errors.sum(-1)
    # Algebraically separate computation to catch a wrong axis/label convention.
    independent = 1 + (p * p).sum(-1) - 2 * p[np.arange(64), target]
    assert np.max(np.abs(total - independent)) < 1e-12
    ids = np.flatnonzero(hidden)
    early = np.zeros(64, bool); early[ids[:len(ids)//2]] = True
    late = hidden & ~early
    out = dict(all=float(total[hidden].mean()))
    for label, mask in (('empty', target == 0), ('occupied', target > 0)):
        selected = hidden & mask
        out[label + '_conditional'] = float(total[selected].mean()) if selected.any() else None
        out[label + '_contribution'] = float((total * mask)[hidden].mean())
        for part, region in (('early', early), ('late', late)):
            out[part+'_'+label+'_contribution'] = float((total * mask * region)[hidden].mean())
    for part, region in (('early', early), ('late', late)):
        out[part+'_conditional'] = float(total[region].mean()) if region.any() else None
    for label, kind in enumerate(TYPES):
        out['class_'+kind] = float(errors[hidden, label].mean())
        out['count_bias_'+kind] = float(p[hidden, label].sum() - (target[hidden] == label).sum())
        if label:
            out['mass_on_empty_'+kind] = float((p[:, label] * (target == 0))[hidden].mean())
    assert abs(out['all'] - out['empty_contribution'] - out['occupied_contribution']) < 1e-12
    assert abs(out['all'] - sum(out['class_'+k] for k in TYPES)) < 1e-12
    assert abs(out['all'] - sum(out[a+'_'+b+'_contribution'] for a in ('early','late') for b in ('empty','occupied'))) < 1e-12
    assert abs(sum(out['count_bias_'+k] for k in TYPES)) < 1e-10
    return out


def aggregate(examples):
    return {k: float(np.mean([e[k] for e in examples if e[k] is not None]))
            if any(e[k] is not None for e in examples) else None for k in examples[0]}


def preflight(seed):
    rng = np.random.default_rng(seed)
    cases = 0
    for _ in range(32):
        y = rng.integers(0, 7, 64); hidden = rng.random(64) > .3
        for p in (np.eye(7)[y], np.full((64,7), 1/7), rng.dirichlet(np.ones(7), 64)):
            out = decompose(p, y, hidden)
            manual = sum(sum((float(p[i,k])-int(y[i] == k))**2 for k in range(7))
                         for i in range(64) if hidden[i]) / int(hidden.sum())
            assert abs(out['all'] - manual) < 1e-12
            cases += 1
    return dict(cases=cases, separateLoopFormula=True, additiveContributions=True)


def square_name(square, side):
    square = square if side == 'white' else square ^ 56
    return 'abcdefgh'[square % 8] + str(square // 8 + 1)


def inspect_case(item, models, games):
    game = games[item['id']]; side = item['side']; ply = item['ply']
    spec = next(s for s in game['streams'] if s['side'] == side)
    with np.load(ROOT/spec['path'], allow_pickle=False) as raw:
        target = raw['targets'][item['index']]
        features = raw['features'][:ply+1]
    probabilities = {}
    for role in ('raw', 'budget'):
        with np.load(ROOT/models[item[role]]/'draws.npz', allow_pickle=False) as draws:
            tokens = draws[item['rawKey']]
            probabilities[role] = (tokens[:,:,None] == np.arange(7)[None,None]).mean(0)
    hidden = ~features[-1,12].reshape(64)
    e = {k: ((v - np.eye(7)[target])**2).sum(-1) for k,v in probabilities.items()}
    order = sorted(np.flatnonzero(hidden).tolist(), key=lambda i: (-abs(e['budget'][i]-e['raw'][i]), i))
    replay = read(ROOT/game['source']); frame = replay['frames'][ply]
    assert frame['ply'] == ply
    squares = []
    for i in order[:8]:
        original = i if side == 'white' else i ^ 56
        assert frame[side][original] == '?'
        char = frame['board'][original]
        expected = 0 if char == '-' else 'pnbrqk'.index(char.lower()) + 1
        assert expected == int(target[i])
        visible = np.flatnonzero(features[:,12].reshape(len(features),64)[:,i])
        last = int(visible[-1]) if len(visible) else None
        last_char = replay['frames'][last][side][original] if last is not None else None
        squares.append(dict(square=square_name(i,side), canonicalIndex=i, trueType=TYPES[int(target[i])],
            lastVisiblePly=last, lastPrivateContents=last_char,
            brierDifference=float(e['budget'][i]-e['raw'][i]),
            probabilities={k:{kind:float(p[i,j]) for j,kind in enumerate(TYPES)} for k,p in probabilities.items()}))
    return dict(**item, source=game['source'], publicReplay='https://www.mit.edu/~6.7980/fow/?tab=arena&game='+item['id'],
        privateObservation=frame[side], recordedNextMove=replay['frames'][ply+1]['move'] if ply+1 < len(replay['frames']) else None,
        largestSquareDifferences=squares, selectionIsPostHoc=True, modelDecision=False)


def run(plan, out):
    save(out/'preflight.json', preflight(plan['fixtureSeed']))
    closed = read(ROOT/plan['closedStatus']); audit = read(ROOT/plan['closedReview'])
    assert closed['processPresent'] is False and closed['state']['status'] == 'completed'
    assert audit['integrityPassed'] and audit['developmentGatePassed'] is False
    index = read(ROOT/plan['dataIndex'])
    games = {g['id']:g for g in index['games'] if g['split'] == 'development'}
    results = {}; summaries = {}; contexts = {}; archived = 0
    empty_values = {k:None for k in decompose(np.full((64,7),1/7), np.zeros(64,dtype=int), np.ones(64,bool))}
    folders = {m['name']:m['folder'] for m in plan['models']}
    for name, folder in folders.items():
        folder = ROOT/folder; saved = read(folder/'development-samples.json')
        assert [g['id'] for g in saved] == list(games)
        rows = []; context_rows = {}
        with np.load(folder/'draws.npz', allow_pickle=False) as draws:
            for game in saved:
                side_means = []
                for side in game['streams']:
                    spec = next(s for s in games[game['id']]['streams'] if s['side'] == side['side'])
                    examples = []
                    with np.load(ROOT/spec['path'], allow_pickle=False) as data:
                        for ex in side['examples']:
                            assert int(data['decisions'][ex['index']]) == ex['ply']
                            tokens = draws[ex['rawKey']]
                            assert tokens.shape == (64,64)
                            hist = (tokens[:,:,None] == np.arange(7)[None,None]).sum(0)
                            assert np.array_equal(hist, ex['histogram'])
                            target = data['targets'][ex['index']]
                            hidden = ~data['features'][ex['ply'],12].reshape(64)
                            values = decompose(hist / 64, target, hidden)
                            for a,b in (('all','all'),('occupied','occupied_conditional'),('early','early_conditional'),('late','late_conditional')):
                                old,new = ex['values'][a],values[b]
                                assert (old is None and new is None) or abs(old-new) < 1e-12
                            examples.append(values); archived += len(tokens)
                            key = (game['id'],side['side'],ex['ply'])
                            assert key not in context_rows
                            context_rows[key] = dict(id=key[0],side=key[1],ply=key[2],group=game['group'],index=ex['index'],rawKey=ex['rawKey'],values=values)
                    if examples: side_means.append(aggregate(examples))
                values = aggregate(side_means) if side_means else dict(empty_values)
                for a,b in (('all','all'),('occupied','occupied_conditional'),('early','early_conditional'),('late','late_conditional')):
                    old,new = game['values'][a],values[b]
                    assert (old is None and new is None) or abs(old-new) < 1e-12
                rows.append(dict(id=game['id'],group=game['group'],values=values))
        results[name] = rows; contexts[name] = context_rows
        summaries[name] = aggregate([r['values'] for r in rows])
        save(out/(name+'-games.json'),rows);save(out/(name+'-contexts.json'),list(context_rows.values()))
    contrasts = {}; cases = []
    for seed in plan['modelSeeds']:
        raw,budget = (f'{a}-{seed}-e24' for a in ('raw','budget'))
        contrasts[str(seed)] = dict(gains={k:summaries[raw][k]-summaries[budget][k] for k in summaries[raw]},
            descriptiveIntervals={k:comparison(results[budget],results[raw],k,plan['bootstrapSeed'],plan['bootstrapDraws'])
                for k in ('empty_contribution','occupied_contribution')})
        assert contexts[raw].keys() == contexts[budget].keys()
        diffs = []
        for key, row in contexts[budget].items():
            ref = contexts[raw][key]
            assert row['index'] == ref['index'] and row['rawKey'] == ref['rawKey']
            diffs.append(dict(**{k:v for k,v in row.items() if k != 'values'},raw=raw,budget=budget,
                              difference=row['values']['all']-ref['values']['all']))
        by_error = sorted(diffs,key=lambda x:(x['difference'],x['id'],x['side'],x['ply']))
        by_hash = sorted(diffs,key=lambda x:hashlib.sha256((str(plan['caseSeed'])+'|'+x['id']+'|'+x['side']+'|'+str(x['ply'])).encode()).hexdigest())
        for label, row in (('largest_improvement',by_error[0]),('largest_deterioration',by_error[-1]),('hash_control',by_hash[0])):
            cases.append(inspect_case(dict(selection=label,**row),folders,games))
    save(out/'cases.json',cases)
    return dict(passed=True,summaries=summaries,contrasts=contrasts,archivedDrawsChecked=archived,
        modelContexts=sum(len(c) for c in contexts.values()),cases=len(cases),sourceScoreParity=True,
        postHocDevelopmentOnly=True,originalGatesUnchanged=True,newInference=False,modelSelection=False,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_): raise TimeoutError('Passive decomposition wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items(): assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan)
            result=run(plan,out)
            for path,digest in plan['hashes'].items(): assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result)
            print(json.dumps({k:v for k,v in result.items() if k not in ('summaries','contrasts')},indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally: signal.alarm(0)


if __name__=='__main__':main()
