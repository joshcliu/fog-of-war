"""Fixed-budget marginal root fits. Frozen private encoders, no playing hook."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from research.selfplay.root_marginal_v2 import RootMarginalScorer, marginal_loss


def read(path): return json.loads(Path(path).read_text())
def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()
def save(path, value):
    with Path(path).open('x') as f: json.dump(value, f, indent=2, allow_nan=False); f.write('\n')


def load(dataset, split, encoder):
    games = []
    for record in read(ROOT / dataset):
        if record['split'] != split: continue
        assert sha(ROOT / record['path']) == record['sha256']
        with np.load(ROOT / record['path'], allow_pickle=False) as arrays:
            data = {k: arrays[k] for k in arrays.files}
        assert len(data['plies']) == record['contexts']
        for key, digest in record['inputArrays'].items():
            assert hashlib.sha256(data[key].tobytes()).hexdigest() == digest
        if record['contexts']:
            assert data['valid'].any(1).all() and data['hidden'].any(1).all()
            assert np.isfinite(data[encoder+'-history']).all() and np.isfinite(data[encoder+'-spatial']).all()
        games.append((record, data))
    assert games
    return games


def training_indices(games):
    active = Counter(r['group'] for r, _ in games if r['contexts'])
    pairs = len(active)
    indices = [(g, i, 1 / pairs / active[r['group']] / r['contexts'])
               for g, (r, _) in enumerate(games) for i in range(r['contexts'])]
    assert abs(sum(w for _, _, w in indices)-1) < 1e-12
    return indices


def batch(games, indices, encoder):
    width = max(int(games[g][1]['valid'][i].sum()) for g, i, _ in indices)
    n = len(indices)
    tokens = np.zeros((n, width, 64), dtype=np.int64)
    valid = np.zeros((n, width), dtype=bool)
    mult = np.ones((n, width), dtype=np.int64)
    history, spatial, targets, hidden, weights = [], [], [], [], []
    for b, (g, i, w) in enumerate(indices):
        a = games[g][1]; r = int(a['valid'][i].sum())
        assert a['valid'][i, :r].all() and not a['valid'][i, r:].any()
        tokens[b, :r] = a['tokens'][i, :r]; valid[b, :r] = True
        mult[b, :r] = a['multiplicity'][i, :r]
        history.append(a[encoder+'-history'][i]); spatial.append(a[encoder+'-spatial'][i])
        targets.append(a['target'][i]); hidden.append(a['hidden'][i]); weights.append(w)
    inputs = (torch.tensor(np.stack(history), dtype=torch.float32),
              torch.tensor(np.stack(spatial), dtype=torch.float32), torch.from_numpy(tokens),
              torch.from_numpy(mult), torch.from_numpy(valid))
    labels = (torch.tensor(np.stack(targets), dtype=torch.long), torch.tensor(np.stack(hidden), dtype=torch.bool))
    return inputs, labels, torch.tensor(weights, dtype=torch.float32)


def optimize(model, games, encoder, spec, seed, progress=None):
    rng = np.random.default_rng(seed); indices = training_indices(games)
    optimizer = torch.optim.AdamW(model.parameters(), lr=spec['learningRate'], weight_decay=spec['weightDecay'])
    records = []; start = time.monotonic()
    for epoch in range(1, spec['epochs']+1):
        model.train(); order = rng.permutation(len(indices)); objective = 0.
        for at in range(0, len(order), spec['batchContexts']):
            chosen = [indices[i] for i in order[at:at+spec['batchContexts']]]
            inputs, labels, importance = batch(games, chosen, encoder)
            optimizer.zero_grad(set_to_none=True)
            losses = marginal_loss(model(*inputs), inputs[2], *labels)
            loss = (losses * importance * len(indices)).mean()
            assert torch.isfinite(loss)
            loss.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
            norm = torch.nn.utils.clip_grad_norm_(model.parameters(), spec['gradientCap'])
            assert torch.isfinite(norm); optimizer.step()
            objective += float((losses.detach()*importance).sum())
        row = dict(epoch=epoch, onlineTrainingObjective=objective, seconds=time.monotonic()-start)
        records.append(row)
        if progress: progress(row)
    return records


@torch.no_grad()
def evaluate(model, games, encoder, output):
    model.eval(); rows = []
    for g, (record, arrays) in enumerate(games):
        n = record['contexts']; weights = np.zeros_like(arrays['uniform-baseline'])
        for at in range(0, n, 16):
            indices = [(g, i, 1.) for i in range(at, min(n, at+16))]
            inputs, _, _ = batch(games, indices, encoder)
            alpha = model(*inputs).double().numpy()
            weights[at:at+len(alpha), :alpha.shape[1]] = alpha
        target = output / (record['split']+'-'+record['id']+'.npz')
        with target.open('xb') as f: np.savez_compressed(f, weights=weights)
        rows.append(dict(id=record['id'], split=record['split'], path=str(target.relative_to(ROOT)), sha256=sha(target)))
    return rows


def metrics(dataset, predictions, encoder, bootstrap_seed):
    records = read(ROOT / dataset); lookup = {r['id']: r for r in predictions}
    fields = ('hiddenBrier', 'occupiedBrier', 'emptyBrier', 'presentPlacementNll')
    arms = ('uniform', 'structure', 'raw', 'marginal')
    groups = {s: {f: defaultdict(list) for f in fields} for s in ('fit', 'development')}
    counts = {s: Counter() for s in groups}
    for record in records:
        prediction = lookup[record['id']]; assert sha(ROOT/prediction['path']) == prediction['sha256']
        with np.load(ROOT/record['path'], allow_pickle=False) as a, np.load(ROOT/prediction['path'], allow_pickle=False) as b:
            per_game = {f: {arm: [] for arm in arms} for f in fields}
            assert b['weights'].shape == a['valid'].shape
            for i in range(record['contexts']):
                valid = a['valid'][i]; tokens = a['tokens'][i, valid]; truth = a['target'][i]; hidden = a['hidden'][i]
                matches = (tokens == truth).all(1)
                for arm in arms:
                    alpha = b['weights'][i, valid] if arm == 'marginal' else a[(encoder if arm == 'raw' else arm)+'-baseline'][i, valid]
                    assert np.isfinite(alpha).all() and (alpha > 0).all() and abs(float(alpha.sum())-1) < 1e-6
                    if arm == 'marginal': assert (alpha >= .5/len(alpha)-1e-7).all()
                    marginal = np.stack([np.bincount(tokens[:,q], weights=alpha, minlength=7) for q in range(64)])
                    error = (marginal-np.eye(7)[truth]).__pow__(2).sum(1)
                    for field, mask in [('hiddenBrier', hidden), ('occupiedBrier', hidden & (truth>0)), ('emptyBrier', hidden & (truth==0))]:
                        if mask.any(): per_game[field][arm].append(float(error[mask].mean()))
                    if matches.any(): per_game['presentPlacementNll'][arm].append(float(-np.log(alpha[matches].sum())))
            for field, values in per_game.items():
                if values['uniform']:
                    counts[record['split']][field] += len(values['uniform'])
                    groups[record['split']][field][record['group']].append({arm: float(np.mean(v)) for arm,v in values.items()})
    result = {}
    for split, fields_data in groups.items():
        result[split] = {}
        for field, pair_data in fields_data.items():
            values = {arm: np.array([np.mean([g[arm] for g in games]) for _,games in sorted(pair_data.items())]) for arm in arms}
            assert len(pair_data) > 0
            rng = np.random.default_rng(bootstrap_seed); draws = rng.integers(0,len(pair_data),(10000,len(pair_data)))
            result[split][field] = dict(groups=len(pair_data), contexts=counts[split][field], means={arm:float(x.mean()) for arm,x in values.items()},
                gains={base:dict(mean=float((values[base]-values['marginal']).mean()), paired95=np.quantile((values[base]-values['marginal'])[draws].mean(1),[.025,.975]).tolist()) for base in arms[:-1]})
    return result


def gates(result):
    values = result['development']; checks = {}
    h = values['hiddenBrier']
    checks['coverage'] = h['groups'] >= 24 and h['contexts'] >= 1000 and values['presentPlacementNll']['contexts'] >= 300
    for base in ('uniform','structure'):
        checks['hiddenGainVs'+base] = h['gains'][base]['mean'] >= .02*h['means'][base]
        checks['positiveIntervalVs'+base] = h['gains'][base]['paired95'][0] > 0
    for base in ('uniform','structure','raw'):
        for field in ('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll'):
            x = values[field]['means']; checks[field+'NoWorseVs'+base] = x['marginal'] <= x[base]
    return dict(passed=all(checks.values()), checks=checks, developmentOnly=True, admitsFreshPredictionValidationOnly=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--seed',type=int,required=True);a=p.parse_args()
    plan=read(a.plan); spec=next(s for s in plan['fits'] if s['seed']==a.seed)
    if hasattr(os,'sched_setaffinity'): os.sched_setaffinity(0,spec['cpus'])
    setup();torch.manual_seed(a.seed)
    out=ROOT/plan['output']/str(a.seed);out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        # Fit process opens only fit-game arrays. Development is opened after the
        # final checkpoint is sealed, without selecting a checkpoint or seed.
        games=load(plan['dataset'],'fit',spec['encoder']);model=RootMarginalScorer()
        epochs=optimize(model,games,spec['encoder'],plan['fit'],a.seed,
            lambda row: save(out/('epoch-%02d.json'%row['epoch']),row))
        path=out/'final.pt'
        with path.open('xb') as f:torch.save(dict(state=model.state_dict(),seed=a.seed,encoder=spec['encoder'],epochs=plan['fit']['epochs']),f)
        save(out/'fit-complete.json',dict(checkpointSha256=sha(path),epochs=epochs,parameters=sum(p.numel() for p in model.parameters()),cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None))
        save(out/'terminal.json',dict(failed=False,seconds=time.monotonic()-start,checkedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()
