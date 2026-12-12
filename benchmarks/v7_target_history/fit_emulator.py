"""Fit matched private reply predictors. The terminal outcome is never a feature or label."""
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.public_policy.learning_data import sha, save
from benchmarks.v7_target_history.emulator import examples, features


def selected(plan):
    origins = json.loads((ROOT / plan['reserved']).read_bytes())['origins']
    reserved = {tuple(o['opening'][:2]) for o in origins}
    games = []
    with gzip.open(ROOT / plan['corpus'], 'rt') as source:
        for line in source:
            if plan['evidence'] not in line:
                continue
            game = json.loads(line)
            if game['study'] not in plan['trainStudies'] + [plan['testStudy']]:
                continue
            players = game['players']
            if {p['name'] for p in players.values()} != {'v7', 'challenger'}:
                continue
            target = next(s for s, p in players.items() if p['name'] == 'v7')
            assert players[target]['evidenceId'] == plan['evidence']
            family = tuple(game['moves'][:2])
            if family in reserved:
                continue
            assert game['timeControl'] == {'baseSeconds': 180, 'incrementSeconds': 2}
            assert game['failedSide'] is None and game['forkOrigin'] is None
            games.append((game, family, target))
    test = {family for game, family, _ in games if game['study'] == plan['testStudy']}
    for game, family, target in games:
        split = 'test' if game['study'] == plan['testStudy'] else 'train'
        if split == 'train' and family in test:
            continue
        yield split, game, family, target


def build(plan):
    datasets = defaultdict(list)
    provenance = []
    for split, game, family, target in selected(plan):
        opponent = 'black' if target == 'white' else 'white'
        n = 0
        streams = [examples(game['frames'], color) for color in (target, opponent)]
        for (target_view, target_move), (other_view, other_move) in zip(*streams):
            for arm, view, move in [('target', target_view, target_move), ('variants', other_view, other_move)]:
                if split == 'test' and arm != 'target':
                    continue
                datasets[split, arm].append((family, game['key'], view['side'], features(view),
                                             view['legal'].index(move)))
            n += 1
        assert n > 0
        provenance.append(dict(split=split, study=game['study'], family=family, game=game['key'],
                               target=target, decisionsPerSeat=n))
    assert len({g['game'] for g in provenance}) == len(provenance)
    assert len(datasets['train','target']) == len(datasets['train','variants'])
    return datasets, provenance


class Menus:
    def __init__(self, rows):
        self.family = [r[0] for r in rows]
        self.game = [r[1] for r in rows]
        self.side = [r[2] for r in rows]
        self.size = np.array([len(r[3]) for r in rows])
        self.start = np.cumsum(self.size) - self.size
        self.y = self.start + [r[4] for r in rows]
        self.x = np.concatenate([r[3] for r in rows]).astype(np.float64)
        games = defaultdict(set)
        counts = Counter(self.game)
        for family, game in zip(self.family, self.game, strict=True):
            games[family].add(game)
        self.weight = np.array([1 / (len(games) * len(games[f]) * counts[g])
                                for f, g in zip(self.family, self.game, strict=True)])
        assert np.isclose(self.weight.sum(), 1)

    def probs(self, theta):
        logits = self.x @ theta
        values = np.exp(logits - np.repeat(np.maximum.reduceat(logits, self.start), self.size))
        return values / np.repeat(np.add.reduceat(values, self.start), self.size)

    def fit(self, plan):
        theta = np.zeros(self.x.shape[1])
        m = np.zeros_like(theta)
        v = np.zeros_like(theta)
        for t in range(1, plan['steps'] + 1):
            residual = self.probs(theta)
            residual[self.y] -= 1
            grad = self.x.T @ (np.repeat(self.weight, self.size) * residual) + plan['ridge'] * theta
            m = .9*m + .1*grad
            v = .999*v + .001*grad**2
            theta -= plan['lr']*(m/(1-.9**t))/(np.sqrt(v/(1-.999**t)) + 1e-8)
        return theta

    def audit(self, theta, color=None):
        p = .97*self.probs(theta)[self.y] + .03/self.size
        games = defaultdict(lambda: defaultdict(list))
        for i, (family, game) in enumerate(zip(self.family, self.game, strict=True)):
            if color is None or self.side[i] == color:
                games[family][game].append(-np.log(p[i]))
        return {' '.join(f): float(np.mean([np.mean(xs) for xs in g.values()])) for f,g in games.items()}


def run(plan_path):
    plan = json.loads(plan_path.read_bytes())
    for item, digest in plan['pins'].items():
        assert sha(ROOT / item) == digest, item
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    datasets, games = build(plan)
    fits = {arm: Menus(datasets['train', arm]).fit(plan) for arm in ('target','variants')}
    test = Menus(datasets['test','target'])
    fits['uniform'] = np.zeros(test.x.shape[1])
    reports = {}
    for color in (None, 'white', 'black'):
        blocks = {k: test.audit(theta, color) for k,theta in fits.items()}
        assert set(blocks['target']) == set(blocks['variants']) == set(blocks['uniform'])
        diff = np.array([blocks['variants'][g]-blocks['target'][g] for g in sorted(blocks['target'])])
        means = {k: float(np.mean(list(v.values()))) for k,v in blocks.items()}
        rng = np.random.default_rng(plan['bootstrapSeed'])
        samples = rng.choice(diff, (10000,len(diff))).mean(axis=1)
        reports[color or 'both'] = dict(meanLogLoss=means, pairedBenefit=float(diff.mean()),
                                        paired95=np.quantile(samples,[.025,.975]).tolist(), families=blocks)
    overall = reports['both']
    m = overall['meanLogLoss']
    passed = bool(m['target'] <= .97*m['variants'] and m['target'] <= .9*m['uniform']
                  and overall['paired95'][0] > 0 and min(reports[c]['pairedBenefit'] for c in ('white','black')) >= 0)
    save(out/'membership.json', games)
    save(out/'models.json', {k:v.tolist() for k,v in fits.items() if k != 'uniform'})
    result = dict(passed=passed, intendedUse='private reply prediction', reports=reports,
                  decisions={f'{s}/{a}':len(rows) for (s,a),rows in datasets.items()},
                  games=dict(Counter(g['split'] for g in games)),
                  families={s:len({g['family'] for g in games if g['split']==s}) for s in ('train','test')},
                  planHash=sha(plan_path))
    save(out/'result.json', result)
    return result


if __name__ == '__main__':
    result=run(Path(sys.argv[1]))
    print(json.dumps({k: v for k,v in result.items() if k!='reports'}))
    print(json.dumps({s:{k:v for k,v in r.items() if k!='families'} for s,r in result['reports'].items()}))
