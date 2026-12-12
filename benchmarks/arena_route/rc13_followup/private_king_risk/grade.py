"""Test whether private king geometry improves held-out loss forecasts."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def fit(features, outcomes):
    prior = np.zeros(features.shape[1])
    prior[1] = 1
    weights = prior.copy()
    penalty = np.eye(len(prior))
    penalty[0, 0] = 0
    for _ in range(80):
        scores = features @ weights
        predicted = np.exp(-np.logaddexp(0, -scores))
        gradient = features.T @ (predicted - outcomes) + penalty @ (weights - prior)
        curvature = features.T @ (features * (predicted * (1 - predicted))[:, None]) + penalty
        step = np.linalg.solve(curvature, gradient)
        weights -= step
        if np.max(abs(step)) < 1e-9:
            return weights
    raise RuntimeError('fit failed to converge')


def arrays(games):
    rows = [(g['pair'], *r[2:]) for g in games for r in g['turns']]
    pairs, prob, king, ray, deaths, opportunity = np.array(rows).T
    prob = np.clip(prob, .001, .999)
    x = np.column_stack((np.ones(len(rows)), np.log(prob/(1-prob)), king, ray))
    return pairs, x, deaths, opportunity


def evaluate(games, models):
    pairs, x, y, opportunity = arrays(games)
    scores = np.stack([x[:, :len(model)] @ model for model in models])
    logloss = np.logaddexp(0, scores) - y * scores
    preds = np.exp(-np.logaddexp(0, -scores))
    delta = logloss[1] - logloss[2]
    # Keep seed pairs with no eligible moves in the resampling universe.
    pair_ids = np.array(sorted({g['pair'] for g in games}))
    sums = np.array([delta[pairs == p].sum() for p in pair_ids])
    sizes = np.array([(pairs == p).sum() for p in pair_ids])
    draws = np.random.default_rng(191329).integers(len(sizes), size=(10000,len(sizes)))
    bootstrap = sums[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    subsets = {}
    for name, selected in [('rememberedRay', x[:, 3] == 1), ('noRay', x[:, 3] == 0),
                           ('kingMoved',x[:, 2] == 1), ('saferAlternative', opportunity == 1),
                           ('rayAndAlternative',(opportunity == 1) & (x[:, 3] == 1))]:
        subsets[name] = dict(turns=int(selected.sum()), losses=int(y[selected].sum()),
                             forecasts=[float(p[selected].sum()) for p in preds])
    return dict(games=len(games), turns=len(y), deaths=int(y.sum()), logLoss=logloss.mean(axis=1).tolist(),
                brier=((preds-y)**2).mean(axis=1).tolist(), improvement=float(delta.mean()),
                interval=np.quantile(bootstrap,[.025,.975]).tolist(), subsets=subsets)


def main(src, dest):
    panels = defaultdict(list)
    excluded = Counter()
    train = []
    all_games = [json.loads(line) for line in gzip.open(src)]
    if len(all_games) != 800 or len({g['replayHash'] for g in all_games}) != 800:
        raise ValueError('missing or duplicate game')
    for game in all_games:
        if 'exclude' in game:
            excluded[game['study']+'/'+game['exclude']] += 1
        elif game['study']=='attack-confirm-v10' and game['pair'] < 60:
            train.append(game)
        else:
            panels[game['study']].append(game)
    train_seeds = {s for g in train for s in g['seeds']}
    if len(train)!=120 or any(train_seeds.intersection(g['seeds']) for games in panels.values() for g in games):
        raise ValueError('seed leak or incomplete training')
    _, x, y, _ = arrays(train)
    models = [fit(x[:, :n], y) for n in (2,3,4)]
    metrics = {panel:evaluate(games,models) for panel,games in panels.items()}
    passed = (all(metrics[k]['interval'][0] > 0 and metrics[k]['subsets']['rememberedRay']['turns']>=20
                  for k in ('attack-confirm-v10','rc12-v10')) and
              all(metrics[k]['improvement']>=0 for k in ('rc12-v9','rc12-v8')))
    result = dict(inputHash=hashlib.sha256(src.read_bytes()).hexdigest(), exclusions=dict(excluded),
                  trainingGames=len(train),trainingTurns=len(y),trainingDeaths=int(y.sum()),
                  models=[m.tolist() for m in models], heldOut=metrics, passed=bool(passed))
    with dest.open('x') as output:
        json.dump(result,output,indent=2)
    for name,p in metrics.items():
        print(name,p['turns'],p['deaths'],p['subsets']['rememberedRay']['turns'],
              p['subsets']['rememberedRay']['losses'],p['improvement'],p['interval'])
    print('Pass:',passed)


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
