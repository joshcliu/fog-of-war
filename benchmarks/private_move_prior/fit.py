"""Bounded two-seed fitting building block; no dispatcher or automatic games.

A separately registered runner must own the compute/source locks, runtime
qualification and deadline. This module never opens held-out test arrays.
"""
import json
from pathlib import Path
import time

import numpy as np
import torch

from benchmarks.private_move_prior.dataset import Corpus, predict, game_mean_loss
from benchmarks.private_move_prior.inventory import sha
from research.move_prior.model import MovePrior

SEEDS = (83910001, 83910002)
SETTINGS = dict(epochs=10, batchSize=128, learningRate=.001, gradientNorm=1.,
                optimizer='Adam', uniformMass=.2, gameEqual=True)


def save(path, value):
    with Path(path).open('x') as stream:
        json.dump(value,stream,indent=2,allow_nan=False); stream.write('\n')


def fit_seed(qualified_export, output, seed, deadline):
    if seed not in SEEDS:
        raise ValueError('Unregistered training seed')
    output = Path(output); output.mkdir(exist_ok=False)
    torch.set_num_threads(1); torch.use_deterministic_algorithms(True)
    torch.manual_seed(seed); generator = np.random.default_rng(seed)
    train = Corpus(qualified_export, {'train'})
    validation = Corpus(qualified_export, {'validation'})
    if train.dataset_sha256 != validation.dataset_sha256:
        raise ValueError('Different qualification manifests')
    model = MovePrior().cpu()
    optimizer = torch.optim.Adam(model.parameters(),lr=SETTINGS['learningRate'])
    epochs = []; started = time.monotonic()
    for epoch in range(1,SETTINGS['epochs']+1):
        model.train(); order = generator.permutation(len(train)); epoch_loss = 0.
        for start in range(0,len(train),SETTINGS['batchSize']):
            if time.monotonic() >= deadline:
                raise TimeoutError('Shared fitting wall budget exhausted; retain all checkpoints')
            indexes = order[start:start+SETTINGS['batchSize']]
            features,actions,mask,labels,weights = train.batch(indexes)
            optimizer.zero_grad(set_to_none=True)
            probs = model(features,actions,mask)
            terms = -probs[torch.arange(len(indexes)),labels].log()*weights
            loss = terms.mean()
            if not torch.isfinite(loss):
                raise ValueError('Nonfinite training loss')
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(model.parameters(),SETTINGS['gradientNorm'])
            if not torch.isfinite(norm):
                raise ValueError('Nonfinite gradient')
            optimizer.step(); epoch_loss += float(terms.detach().sum())
        # Only validation loss selects an epoch. Every checkpoint is preserved;
        # both seeds must finish before any test-set predictions are allowed.
        val_loss = game_mean_loss(validation,predict(model,validation))
        path = output/f'epoch-{epoch:02d}.pt'
        checkpoint = dict(state=model.state_dict(),seed=seed,epoch=epoch,settings=SETTINGS,
                          datasetSha256=train.dataset_sha256)
        with path.open('xb') as stream:
            torch.save(checkpoint,stream)
        row = dict(epoch=epoch,trainLoss=epoch_loss/len(train),validationLoss=val_loss,
                   checkpoint=path.name,sha256=sha(path),elapsedSeconds=time.monotonic()-started)
        epochs.append(row); save(output/f'epoch-{epoch:02d}.json',row)
    selected = min(epochs,key=lambda row:(row['validationLoss'],row['epoch']))
    receipt = dict(completed=True,seed=seed,settings=SETTINGS,epochs=epochs,selected=selected,
        datasetSha256=train.dataset_sha256,trainingDecisions=len(train),validationDecisions=len(validation),
        openedSplits=['train','validation'],openedFiles=train.opened+validation.opened,
        testPredictions=0,sourceSha256=sha(__file__),elapsedSeconds=time.monotonic()-started,
        modelFitted=True,strengthEvidence=False)
    save(output/'receipt.json',receipt)
    return receipt
