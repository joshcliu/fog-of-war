"""Four fixed value representations, two seeds, sealed held-out evaluation."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from torch import nn
from benchmarks.belief_value.data import read, save, sha, weights, aggregate
from benchmarks.belief_value.features import encode
from benchmarks.belief_value.model_v2 import Critic

ARMS = ('calibration', 'history', 'marginal', 'joint')


def setup():
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False


def arrays(rows):
    encoded = [encode(r['features']) for r in rows]
    return [torch.from_numpy(np.stack([r[i] for r in encoded])) for i in range(5)]


def predictions(model, data, device):
    model.eval(); result = []
    with torch.no_grad():
        for begin in range(0, len(data[0]), 128):
            result.append(model(*(x[begin:begin+128].to(device) for x in data)).sigmoid().cpu())
    return torch.cat(result).numpy()


def brier(rows, probabilities):
    values = (probabilities-np.array([r['label'] for r in rows]))**2
    return float(np.mean(list(aggregate(rows, values).values())))


def train(plan, arm, seed, output, requested):
    setup(); torch.manual_seed(seed); rng = np.random.default_rng(seed)
    device = torch.device(requested)
    if requested == 'cuda':
        assert torch.cuda.is_available() and torch.cuda.device_count() == 1
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(.9, 32*1024**3/total), 0)
    data = ROOT/plan['output']/'data'
    rows = read(data/'train.json'); valid = read(data/'validation.json')
    assert {r['group'] for r in rows}.isdisjoint({r['group'] for r in valid})
    began = time.monotonic(); x = arrays(rows); vx = arrays(valid)
    y = torch.tensor([r['label'] for r in rows], dtype=torch.float32)
    w = torch.tensor(weights(rows), dtype=torch.float32)
    model = Critic(arm).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.02 if arm == 'calibration' else .001, weight_decay=.01)
    criterion = nn.BCEWithLogitsLoss(reduction='none'); epochs = []; valid_predictions = []
    for epoch in range(1, plan['epochs']+1):
        model.train(); order = rng.permutation(len(rows))
        for begin in range(0, len(order), 128):
            ix = order[begin:begin+128]; optimizer.zero_grad(set_to_none=True)
            logits = model(*(v[ix].to(device) for v in x))
            loss = (criterion(logits, y[ix].to(device))*w[ix].to(device)).mean()
            assert torch.isfinite(loss); loss.backward()
            norm = nn.utils.clip_grad_norm_(model.parameters(), 1.); assert torch.isfinite(norm)
            optimizer.step()
        p = predictions(model, vx, device); assert np.isfinite(p).all()
        valid_predictions.append(p.tolist())
        checkpoint = output/f'epoch-{epoch:02d}.pt'
        with checkpoint.open('xb') as handle:
            torch.save(dict(arm=arm, seed=seed, epoch=epoch,
                            state={k:v.detach().cpu() for k,v in model.state_dict().items()}), handle)
        epochs.append(dict(epoch=epoch, validationBrier=brier(valid,p),
                           checkpoint=str(checkpoint.relative_to(ROOT)), sha256=sha(checkpoint)))
        assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 <= 24*1024**3
    save(output/'validation-predictions.json',dict(ids=[r['id'] for r in valid], predictions=valid_predictions))
    result = dict(passed=True, arm=arm, seed=seed, epochs=epochs,
        selected=min(epochs, key=lambda r:(r['validationBrier'], r['epoch'])),
        parameters=sum(p.numel() for p in model.parameters()), seconds=time.monotonic()-began,
        trainRows=len(rows), validationRows=len(valid), device=str(device),
        gpuName=torch.cuda.get_device_name() if requested == 'cuda' else None,
        gpuPeakBytes=torch.cuda.max_memory_allocated() if requested == 'cuda' else 0,
        maximumRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
        validationPredictionsSha256=sha(output/'validation-predictions.json'),
        environment=dict(python=sys.version, torch=torch.__version__, numpy=np.__version__,
                         visibleDevices=os.environ.get('CUDA_VISIBLE_DEVICES'), cpus=sorted(os.sched_getaffinity(0))),
        openedDataFiles={str((data/name).relative_to(ROOT)):sha(data/name) for name in ('train.json','validation.json')},
        testPredictions=0)
    save(output/'result.json', result)


def phase(row):
    ply = row['features']['ply']
    return 'early' if ply < 40 else 'middle' if ply < 80 else 'late'


def subgroup_value(row, field):
    return phase(row) if field == 'phase' else row['features'][field]


def latency(model, rows):
    # Input selection uses sample counts and identifiers only, never targets.
    chosen = sorted(rows, key=lambda r:(-len(r['features']['boards']), r['id']))[:32]
    assert len(chosen) == 32
    def call(row):
        inputs = [torch.from_numpy(x).unsqueeze(0) for x in encode(row['features'])]
        return model(*inputs)
    with torch.no_grad():
        for row in chosen: call(row)
        samples = []
        for _ in range(10):
            for row in chosen:
                began = time.perf_counter(); value = call(row)
                samples.append((time.perf_counter()-began)*1000); assert torch.isfinite(value).all()
        cached = arrays(chosen)
        for _ in range(20): model(*cached)
        batch = []
        for _ in range(200):
            began = time.perf_counter(); model(*cached); batch.append((time.perf_counter()-began)*1000)
    return dict(ids=[r['id'] for r in chosen], worlds=[len(r['features']['boards']) for r in chosen],
        samplesMilliseconds=samples, p95Milliseconds=float(np.percentile(samples,95)),
        cachedBatch32Milliseconds=batch, cachedBatch32P95Milliseconds=float(np.percentile(batch,95)))


def evaluate(plan, output):
    setup(); rows = read(output/'data/test.json'); groups = sorted({r['group'] for r in rows})
    assert len(groups) >= 24
    # All eight validation-selected checkpoints must already exist before any
    # test inference. No held-out selection or joint-seed cherry-picking.
    selected = {}
    for arm in ARMS:
        for seed in plan['seeds']:
            key = f'{arm}-{seed}'; fit = read(output/key/'result.json')
            assert fit['selected'] == min(fit['epochs'],key=lambda e:(e['validationBrier'],e['epoch']))
            selected[key] = fit['selected']; assert sha(ROOT/fit['selected']['checkpoint']) == fit['selected']['sha256']
    save(output/'selected-before-test.json', selected)
    values = {}; probabilities = {}; latencies = {}; x = arrays(rows)
    y = np.array([r['label'] for r in rows])
    for arm in ARMS:
        for seed in plan['seeds']:
            key = f'{arm}-{seed}'; checkpoint = selected[key]
            model = Critic(arm)
            state = torch.load(ROOT/checkpoint['checkpoint'], map_location='cpu', weights_only=True)
            assert state['arm'] == arm and state['seed'] == seed and state['epoch'] == checkpoint['epoch']
            model.load_state_dict(state['state']); model.eval()
            p = predictions(model,x,'cpu'); assert np.isfinite(p).all() and ((p>=0)&(p<=1)).all()
            probabilities[key] = p.tolist(); values[key] = aggregate(rows,(p-y)**2)
            if arm == 'joint': latencies[key] = latency(model,rows)
    indices = np.random.default_rng(plan['bootstrapSeed']).integers(0,len(groups),(10000,len(groups)))
    comparisons = []; passed = True
    for seed in plan['seeds']:
        key = f'joint-{seed}'; joint = np.array([values[key][g] for g in groups])
        for arm in ('calibration','history','marginal'):
            basekey = f'{arm}-{seed}'; base = np.array([values[basekey][g] for g in groups]); gain = base-joint
            relative = float(gain.mean()/base.mean()) if base.mean() else 0.
            interval = np.percentile(gain[indices].mean(axis=1),[2.5,97.5]).tolist(); subgroups = []
            for field in ('opponentPolicy','side','phase'):
                for value in sorted({subgroup_value(r,field) for r in rows}):
                    ix = [i for i,r in enumerate(rows) if subgroup_value(r,field)==value]; sub = [rows[i] for i in ix]
                    jp = np.array([probabilities[key][i] for i in ix]); bp = np.array([probabilities[basekey][i] for i in ix])
                    subgroups.append(dict(field=field,value=value,groups=len({r['group'] for r in sub}),
                                          rows=len(sub),brierRegression=brier(sub,jp)-brier(sub,bp)))
            ok = relative >= .05 and interval[0] > 0 and all(s['brierRegression'] <= .02 for s in subgroups)
            passed &= ok
            comparisons.append(dict(seed=seed,comparator=arm,relativeBrierGain=relative,
                paired95Gain=interval,subgroups=subgroups,passed=bool(ok)))
    latency_ok = all(v['p95Milliseconds'] <= 50 for v in latencies.values())
    save(output/'predictions.json',dict(ids=[r['id'] for r in rows],groups=groups,predictions=probabilities,checkpoints=selected))
    save(output/'evaluation.json',dict(groupBrier=values,comparisons=comparisons,latencies=latencies,
        predictionPassed=bool(passed),latencyPassed=bool(latency_ok),gatesPassed=bool(passed and latency_ok),
        strengthEvidence=False,automaticGames=False,defaultChanged=False))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--arm',choices=ARMS); parser.add_argument('--seed',type=int)
    parser.add_argument('--output',type=Path,required=True); parser.add_argument('--evaluate',action='store_true')
    parser.add_argument('--device',choices=('cpu','cuda'),default='cpu'); args = parser.parse_args()
    plan = read(args.plan)
    if args.evaluate: evaluate(plan,args.output)
    else:
        assert args.seed in plan['seeds']; train(plan,args.arm,args.seed,args.output,args.device)


if __name__ == '__main__': main()
