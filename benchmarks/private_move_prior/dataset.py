"""Load only explicitly allowed splits from a qualified, sealed private export."""
from pathlib import Path

import numpy as np
import torch

from benchmarks.private_move_prior.inventory import read, sha


class Corpus:
    def __init__(self, root, splits):
        root = Path(root)
        if not splits or not set(splits) <= {'train', 'validation', 'test-group', 'test-family'}:
            raise ValueError('Explicit known splits are required')
        if set(splits) & {'train', 'validation'} and set(splits) & {'test-group', 'test-family'}:
            raise ValueError('Training and held-out data cannot share a loader')
        gate = read(root/'gate.json')
        manifest = read(root/'export/dataset.json')
        if not (gate['passed'] and gate['contracts']['passed'] and gate['independentReview']['passed']):
            raise ValueError('The export has not passed qualification')
        if sha(root/'export/dataset.json') != gate['datasetSha256']:
            raise ValueError('Qualified dataset manifest changed')
        self.rows, self.games, self.opened = [], [], []
        self.dataset_sha256 = gate['datasetSha256']
        for spec in manifest['records']:
            if spec['split'] not in splits:
                continue
            folder = root/'export'/spec['directory']
            if sha(folder/'record.json') != spec['recordSha256']:
                raise ValueError('Qualified game record changed')
            record = read(folder/'record.json')
            game_index = len(self.games)
            first = len(self.rows)
            for role in record['roles']:
                path = folder/role['file']
                if sha(path) != role['sha256']:
                    raise ValueError('Qualified private arrays changed')
                self.opened.append(str(path))
                with np.load(path, allow_pickle=False) as arrays:
                    for i, label in enumerate(arrays['labels']):
                        mask = arrays['mask'][i]
                        if not mask[label]:
                            raise ValueError('Label is outside the legal action set')
                        # Export padding is trailing. Reject a future exporter
                        # change instead of silently changing label indices.
                        n = int(mask.sum())
                        if not mask[:n].all() or mask[n:].any():
                            raise ValueError('Noncontiguous export padding')
                        self.rows.append(dict(features=arrays['features'][i].copy(),
                            actions=arrays['actions'][i,:n].copy(), label=int(label),
                            capture=bool(arrays['captures'][i]),
                            baseline=arrays['baseline'][i,:n].copy(), game=game_index))
            count = len(self.rows)-first
            if count != spec['decisions'] or not count:
                raise ValueError('Incomplete qualified game')
            self.games.append(dict(id=spec['id'], group=spec['group'], family=spec['family'],
                split=spec['split'], first=first, count=count))
        if not self.games:
            raise ValueError('Requested split contains no qualified games')
        # A complete epoch visits every decision once. Multiplying a minibatch
        # mean by these weights gives each game equal expected loss weight.
        self.weights = np.asarray([len(self.rows)/(len(self.games)*self.games[r['game']]['count'])
                                   for r in self.rows], dtype=np.float32)

    def __len__(self):
        return len(self.rows)

    def batch(self, indexes):
        rows = [self.rows[int(i)] for i in indexes]
        if not rows:
            raise ValueError('Empty batch')
        n = max(len(r['actions']) for r in rows)
        actions = np.zeros((len(rows),n,3),dtype=np.int64)
        mask = np.zeros((len(rows),n),dtype=np.bool_)
        for i,row in enumerate(rows):
            count = len(row['actions'])
            actions[i,:count] = row['actions']; mask[i,:count] = True
        return (torch.tensor(np.stack([r['features'] for r in rows]),dtype=torch.float32),
                torch.from_numpy(actions), torch.from_numpy(mask),
                torch.tensor([r['label'] for r in rows],dtype=torch.int64),
                torch.from_numpy(self.weights[np.asarray(indexes,dtype=np.int64)]))


def predict(model, corpus, batch_size=128):
    """No optimizer, rollout, search, test-time fitting or recurrent memory."""
    model.eval(); predictions = []
    with torch.inference_mode():
        for start in range(0,len(corpus),batch_size):
            indexes = np.arange(start,min(start+batch_size,len(corpus)))
            features,actions,mask,_,_ = corpus.batch(indexes)
            result = model(features,actions,mask).cpu().numpy()
            for row,p in zip([corpus.rows[i] for i in indexes],result,strict=True):
                n = len(row['actions']); p = p[:n].astype(np.float64)
                if not np.isfinite(p).all() or abs(p.sum()-1)>2e-6 or (p < .2/n-1e-7).any():
                    raise ValueError('Invalid model distribution')
                predictions.append(p)
    return predictions


def game_mean_loss(corpus, predictions):
    if len(predictions) != len(corpus):
        raise ValueError('Incomplete predictions')
    values = -np.log([p[r['label']] for r,p in zip(corpus.rows,predictions,strict=True)])
    return float(np.mean([values[g['first']:g['first']+g['count']].mean() for g in corpus.games]))
