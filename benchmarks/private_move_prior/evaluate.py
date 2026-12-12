"""Held-out evaluation after both fixed-seed training receipts are sealed.

Prediction validity and CPU integration latency are distinct gates. This reader
cannot promote a bot or launch a game, even when prediction improves.
"""
from pathlib import Path

import numpy as np
import torch

from benchmarks.private_move_prior.dataset import Corpus, predict
from benchmarks.private_move_prior.fit import SEEDS, SETTINGS, save
from benchmarks.private_move_prior.inventory import read, sha
from benchmarks.private_move_prior.metrics import probability_metrics, prediction_gate
from research.move_prior.model import MovePrior


def sealed_models(fitting, expected_dataset):
    """Validate every seed/checkpoint before opening any held-out arrays."""
    models = []
    for seed in SEEDS:
        directory = Path(fitting)/str(seed)
        receipt_path = directory/'receipt.json'; receipt = read(receipt_path)
        if not (receipt['completed'] and receipt['seed']==seed and receipt['settings']==SETTINGS):
            raise ValueError('Unqualified or altered fitting receipt')
        if receipt['openedSplits']!=['train','validation'] or receipt['testPredictions']!=0:
            raise ValueError('Fitting touched a held-out split')
        if receipt['datasetSha256']!=expected_dataset or len(receipt['epochs'])!=10:
            raise ValueError('Incomplete fitting or different dataset')
        if [r['epoch'] for r in receipt['epochs']]!=list(range(1,11)):
            raise ValueError('Missing training epoch')
        for epoch in receipt['epochs']:
            if not np.isfinite([epoch['trainLoss'],epoch['validationLoss']]).all():
                raise ValueError('Nonfinite fitting metrics')
            if sha(directory/epoch['checkpoint'])!=epoch['sha256']:
                raise ValueError('Epoch checkpoint changed')
        selected = min(receipt['epochs'],key=lambda r:(r['validationLoss'],r['epoch']))
        if receipt['selected']!=selected:
            raise ValueError('Selection does not match validation-only rule')
        models.append(dict(seed=seed,path=directory/selected['checkpoint'],
            checkpointSha256=selected['sha256'],receiptSha256=sha(receipt_path),epoch=selected['epoch']))
    return models


def evaluate(qualified_export, fitting, output):
    output = Path(output); output.mkdir(exist_ok=False)
    gate = read(Path(qualified_export)/'gate.json')
    models = sealed_models(fitting,gate['datasetSha256'])
    # Write this immutable selection record before the first test array is read.
    save(output/'selection.json',[dict(m,path=str(m['path'])) for m in models])
    corpus = Corpus(qualified_export,{'test-group','test-family'})
    if len({g['group'] for g in corpus.games})<20:
        raise ValueError('Insufficient independent held-out groups')
    torch.set_num_threads(1); results = []
    for selected in models:
        checkpoint = torch.load(selected['path'],map_location='cpu',weights_only=True)
        if not (checkpoint['settings']==SETTINGS and checkpoint['seed']==selected['seed']
                and checkpoint['epoch']==selected['epoch']
                and checkpoint['datasetSha256']==corpus.dataset_sha256):
            raise ValueError('Selected checkpoint metadata differs from fitting receipt')
        model = MovePrior().cpu(); model.load_state_dict(checkpoint['state'],strict=True)
        predictions = predict(model,corpus)
        records = {key:[] for key in ('candidate','uniform','native')}
        offsets = [0]; flat = []; native = []; actions = []; labels = []
        for i,(row,probs) in enumerate(zip(corpus.rows,predictions,strict=True)):
            game = corpus.games[row['game']]
            meta = dict(game=game['id'],group=game['group'],split=game['split'],family=game['family'],
                        decision=i-game['first'],capture=row['capture'])
            for name,p in [('candidate',probs),('uniform',np.full(len(probs),1/len(probs))),
                           ('native',row['baseline'])]:
                records[name].append(dict(meta,**probability_metrics(p,row['label'])))
            flat.extend(probs); native.extend(row['baseline']); actions.extend(row['actions'])
            offsets.append(len(flat)); labels.append(row['label'])
        seed = selected['seed']; arrays = output/f'{seed}-predictions.npz'
        np.savez_compressed(arrays,probabilities=np.asarray(flat),native=np.asarray(native),
                            actions=np.asarray(actions),offsets=np.asarray(offsets),labels=np.asarray(labels))
        save(output/f'{seed}-records.json',records)
        result = prediction_gate(records['candidate'],{k:records[k] for k in ('uniform','native')})
        result.update(seed=seed,epoch=selected['epoch'],checkpointSha256=selected['checkpointSha256'],
                      predictionsSha256=sha(arrays),recordsSha256=sha(output/f'{seed}-records.json'))
        save(output/f'{seed}-result.json',result); results.append(result)
    report = dict(predictionPassed=all(r['passed'] for r in results),seeds=results,
        openedSplits=['test-group','test-family'],openedFiles=corpus.opened,
        datasetSha256=corpus.dataset_sha256,sourceSha256=sha(__file__),
        cpuLatencyPassed=None,independentReviewPassed=None,offlineValidityPassed=False,
        strengthEvidence=False,automaticGames=False,defaultChanged=False)
    save(output/'result.json',report)
    return report
