"""Two matched policy arms and seeds; select by validation before test access."""
from pathlib import Path
import os, resource, time
import numpy as np
import torch
from torch import nn
from benchmarks.public_policy.learning_data import read, save, sha, arrays, weights, identifier, aggregate, mean
from benchmarks.public_policy.learning_fit import setup, predict, latency
from benchmarks.public_policy.learning_metrics import score, row_scores
from research.private_rollout_policy import model


def fit(job):
    os.environ['CUDA_VISIBLE_DEVICES'] = str(job['gpu'])
    os.sched_setaffinity(0, {job['cpu']}); setup()
    assert torch.cuda.is_available() and torch.cuda.device_count() == 1
    torch.cuda.set_per_process_memory_fraction(.25)
    root = Path(job['root']); out = root/job['output']; out.mkdir(exist_ok=False)
    data = root/job['data']; train = read(data/'train.json'); valid = read(data/'validation.json')
    x, vx = arrays(train), arrays(valid)
    torch.manual_seed(job['seed']); rng = np.random.default_rng(job['seed'])
    net = model(job['arm']).cuda(); optimizer = torch.optim.AdamW(net.parameters(), lr=.001, weight_decay=.01)
    w = torch.tensor(weights(train), dtype=torch.float32)
    y = torch.tensor([r['features']['legal'].index(r['target']) for r in train])
    began = time.monotonic(); epochs = []
    for epoch in range(1, job['epochs']+1):
        net.train(); order = rng.permutation(len(train))
        for start in range(0, len(order), 256):
            ix = order[start:start+256]; optimizer.zero_grad(set_to_none=True)
            probabilities = net(*(v[ix].cuda() for v in x))
            selected = probabilities.gather(1, y[ix].cuda()[:, None]).squeeze(1)
            loss = (-selected.log()*w[ix].cuda()).mean(); assert torch.isfinite(loss)
            loss.backward(); assert torch.isfinite(nn.utils.clip_grad_norm_(net.parameters(), 1.)); optimizer.step()
        probabilities = predict(net, vx, 'cuda'); metric = score(valid, probabilities)
        path = out/f'epoch-{epoch:02d}.pt'
        with path.open('xb') as f:
            torch.save(dict(arm=job['arm'], seed=job['seed'], epoch=epoch,
                            state={k: v.detach().cpu() for k,v in net.state_dict().items()}), f)
        entry = dict(epoch=epoch, validationNll=metric['nll'], top3=metric['top3'],
                     checkpoint=str(path.relative_to(root)), sha256=sha(path))
        epochs.append(entry); save(out/f'epoch-{epoch:02d}.json', entry)
        assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 < 12*1024**3
    result = dict(arm=job['arm'], seed=job['seed'], epochs=epochs,
                  selected=min(epochs, key=lambda e:(e['validationNll'], e['epoch'])),
                  seconds=time.monotonic()-began, gpu=job['gpu'], cpu=job['cpu'],
                  parameters=sum(p.numel() for p in net.parameters()), testPredictions=0,
                  openedDataFiles={str((data/n).relative_to(root)):sha(data/n) for n in ('train.json','validation.json')})
    save(out/'result.json', result); return result


def comparison(rows, a, b, seed):
    sa, sb = row_scores(rows, a), row_scores(rows, b); slices = {}
    for name, indices in [('all', list(range(len(rows)))), ('postOpening', [i for i,r in enumerate(rows) if r['features']['ply'] >= 24])]:
        sub = [rows[i] for i in indices]
        ca, cb = aggregate(sub, sa['nll'][indices]), aggregate(sub, sb['nll'][indices]); keys = sorted(ca)
        delta = np.array([ca[k]-cb[k] for k in keys]); ix = np.random.default_rng(seed).integers(0, len(keys), (10000, len(keys)))
        interval = np.percentile(delta[ix].mean(1), [2.5,97.5]).tolist()
        baseline = float(np.mean(list(cb.values())))
        nll = mean(sub, sa['nll'][indices]); top3 = mean(sub, sa['top3'][indices]); controlTop3 = mean(sub, sb['top3'][indices])
        uniform = mean(sub, [np.log(len(r['features']['legal'])) for r in sub])
        slices[name] = dict(groups=len(keys), rows=len(sub), nll=nll, controlNll=baseline, top3=top3,
                            controlTop3=controlTop3, paired95NllDifference=interval, uniformNll=uniform,
                            noninferior=interval[1] <= .03*baseline and top3 >= controlTop3-.02,
                            competence=top3 >= .60 and nll <= .8*uniform)
    return dict(slices=slices, noninferiorityGate=all(s['noninferior'] for s in slices.values()),
                competenceGate=all(s['competence'] for s in slices.values()))


def evaluate(root, out, plan, fits):
    selected = {f"{f['arm']}-{f['seed']}": f['selected'] for f in fits}
    save(out/'selected-before-test.json', selected)
    rows = read(out/'data/test.json'); x = arrays(rows); probabilities = {}; metrics = {}; times = {}
    for key, item in sorted(selected.items()):
        assert sha(root/item['checkpoint']) == item['sha256']
        loaded = torch.load(root/item['checkpoint'], map_location='cpu', weights_only=True)
        net = model(loaded['arm']); net.load_state_dict(loaded['state']); net.eval()
        probabilities[key] = predict(net, x, 'cpu'); metrics[key] = score(rows, probabilities[key]); times[key] = latency(net, rows)
    with (out/'test-probabilities.npz').open('xb') as f: np.savez_compressed(f, **probabilities)
    save(out/'test-ids.json', [identifier(r) for r in rows]); save(out/'latencies.json', times)
    comparisons = {str(s):comparison(rows, probabilities[f'restricted-{s}'], probabilities[f'current-{s}'], plan['bootstrapSeed']) for s in plan['modelSeeds']}
    fast = all(times[f'restricted-{s}']['singleP95'] <= 10 and times[f'restricted-{s}']['batch32P95'] <= 50 for s in plan['modelSeeds'])
    noninferior = all(c['noninferiorityGate'] for c in comparisons.values())
    competence = all(c['competenceGate'] for c in comparisons.values())
    result = dict(metrics=metrics, comparisons=comparisons, noninferiorityGate=noninferior,
                  competenceGate=competence, latencyGate=fast, offlineGate=noninferior and competence and fast,
                  nextRole='Separately registered rollout diagnostic only', automaticGames=False,
                  playingGames=0, strengthQualified=False)
    save(out/'gate.json', result); return result
