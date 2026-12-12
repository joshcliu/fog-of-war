"""Fit an opponent action model on the mover's information and score untouched games."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize


class Choices:
    def __init__(self, data, decisions, bits):
        self.sizes = data['sizes'][decisions]
        self.starts = np.cumsum(self.sizes, dtype=np.int64) - self.sizes
        self.y = self.starts + data['chosen'][decisions]
        flat = np.repeat(decisions, data['sizes'])
        self.base = data['base'][flat]
        self.logbase = np.log(self.base)
        self.mask = data['mask'][flat]
        self.features = np.column_stack([self.logbase] + [
            ((self.mask >> bit) & 1) for bit in range(bits)])

    def predict(self, beta):
        z = self.logbase + self.features @ beta
        z -= np.repeat(np.maximum.reduceat(z, self.starts), self.sizes)
        s = np.exp(z)
        s /= np.repeat(np.add.reduceat(s, self.starts), self.sizes)
        return .95 * s + .05 * self.base, s

    def loss(self, beta):
        p, s = self.predict(beta)
        y = self.y
        responsibility = .95 * s[y] / p[y]
        d = s * np.repeat(responsibility, self.sizes)
        d[y] -= responsibility
        decay = .0005
        return (-np.log(p[y]).mean() + .5 * decay * (beta @ beta),
                (d @ self.features) / len(y) + decay * beta)

    def scores(self, p):
        pmax = np.maximum.reduceat(p, self.starts)
        indexes = np.arange(len(p))
        pick = np.minimum.reduceat(np.where(p == np.repeat(pmax, self.sizes), indexes, len(p)), self.starts)
        reverse = (self.mask & (1 << 5)) != 0
        return dict(nll=-np.log(p[self.y]), brier=1+np.add.reduceat(p*p,self.starts)-2*p[self.y],
                    pick=pick-self.starts, correct=pick==self.y, reversal=reverse[self.y],
                    reversalProbability=np.add.reduceat(p*reverse,self.starts))


def load(directory):
    with np.load(directory/'moves.npz') as archive:
        data = dict(archive)
    meta = json.loads((directory/'inventory.json').read_text())
    records = sorted(meta['records'].values(), key=lambda r:r['index'])
    if [r['index'] for r in records] != list(range(len(records))):
        raise ValueError('Game index discontinuity')
    return data,meta,records


def evaluate(data, selected, models):
    out = {}
    for name, bits in [('control',4),('memory',11)]:
        panel = Choices(data,selected,bits)
        if name=='control':
            out['table'] = panel.scores(panel.base)
        out[name] = panel.scores(panel.predict(np.array(models[name]))[0])
    return out


def means(out):
    return {name:{k:float(v.mean()) for k,v in scores.items() if k!='pick'} for name,scores in out.items()}


def fit(directory, dest):
    data,meta,records = load(directory)
    groups = np.array([r['group'] for r in records])[data['game']]
    models = {}
    for name,bits in [('control',4),('memory',11)]:
        panel = Choices(data,groups=='train',bits)
        opt = minimize(panel.loss,np.zeros(bits+1),jac=True,method='L-BFGS-B',
                       options={'maxiter':250,'ftol':1e-13,'gtol':1e-7})
        if not opt.success:
            raise RuntimeError(opt.message)
        models[name] = opt.x.tolist()
    validation = means(evaluate(data,groups=='validation',models))
    passed = all(validation['memory'][k] < validation['control'][k] for k in ('nll','brier'))
    lock = dict(models=models,validation=validation,validationPassed=passed,
                trainDecisions=int(sum(groups=='train')),validationDecisions=int(sum(groups=='validation')),
                **{k:meta[k] for k in ('archive','table','exporter','exclusions','developmentOpenings')})
    with dest.open('x') as f: json.dump(lock,f,sort_keys=True)
    print(json.dumps({k:v for k,v in lock.items() if k in ('validation','validationPassed','trainDecisions','validationDecisions')}))


def summarize(out, selected, games, turns, records):
    scores = {n:{k:v[selected] for k,v in s.items()} for n,s in out.items()}
    subgames = games[selected]
    if not len(subgames): return {'pairs':0,'decisions':0}
    pairs = np.array([r['pair'] for r in records])[subgames]
    pairnames, inverse = np.unique(pairs,return_inverse=True)
    count = np.bincount(inverse)
    diff = scores['control']['nll'] - scores['memory']['nll']
    loss = np.bincount(inverse,weights=diff)
    samples = np.random.default_rng(20261130).integers(len(count),size=(5000,len(count)))
    ci = np.quantile(loss[samples].sum(1)/count[samples].sum(1),[.025,.975]).tolist()
    phase = {}
    for name,mask in [('11to24',turns[selected]<25),('25plus',turns[selected]>=25)]:
        if not mask.any():continue
        phase[name] = dict(decisions=int(mask.sum()),observed=float(scores['memory']['reversal'][mask].mean()),
                           predicted={n:float(s['reversalProbability'][mask].mean()) for n,s in scores.items()},
                           topChanged=int((scores['control']['pick'][mask]!=scores['memory']['pick'][mask]).sum()))
    avg = means(scores)
    return dict(decisions=len(subgames),games=len(np.unique(subgames)),pairs=len(pairnames),
                relativeNLL=float(diff.mean()/avg['control']['nll']),paired95NLL=ci,metrics=avg,phase=phase)


def test(directory, lockpath, dest):
    lock=json.loads(lockpath.read_text())
    data,meta,records=load(directory)
    if not lock['validationPassed'] or any(meta[k]!=lock[k] for k in ('table','exporter')):
        raise ValueError('Development lock mismatch')
    games=data['game']
    out=evaluate(data,np.ones(len(games),dtype=bool),lock['models'])
    opponent=np.array([r['opponent'] for r in records])[games]
    novel=np.array([r['novelPair'] for r in records])[games]
    panels={}
    passed=True
    for opp in ('v10','v9','v8'):
        primary=summarize(out,(opponent==opp)&novel,games,data['turn'],records)
        panels[opp]=dict(novel=primary,all=summarize(out,opponent==opp,games,data['turn'],records))
        if primary['pairs']<20:
            passed=False
        if primary['decisions']:
            m=primary['metrics']
            if any(m['memory'][k]>=m['control'][k] for k in ('nll','brier')):passed=False
            if opp=='v10' and (primary['relativeNLL']<.01 or primary['paired95NLL'][0]<=0):passed=False
    report=dict(passed=passed,panels=panels,archive=meta['archive'],exclusions=meta['exclusions'],
                lock=hashlib.sha256(lockpath.read_bytes()).hexdigest())
    with dest.open('x') as f:json.dump(report,f,sort_keys=True,indent=2)
    print('Gate',passed,[(k,v['novel']['pairs'],round(v['novel'].get('relativeNLL',0),4)) for k,v in panels.items()])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['fit','test'])
    p.add_argument('files',nargs='+',type=Path)
    args=p.parse_args()
    (fit if args.stage=='fit' else test)(*args.files)
