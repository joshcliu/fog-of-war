"""Synthetic-only end-to-end optimizer/checkpoint/evaluator exercise.

These arrays deliberately encode a trivial learnable task. They are not chess
trajectories, and their checkpoints must never be used as playing candidates.
"""
from pathlib import Path
import time

import numpy as np
import torch

from benchmarks.private_move_prior.dataset import Corpus, predict, game_mean_loss
from benchmarks.private_move_prior.evaluate import evaluate
from benchmarks.private_move_prior.fit import fit_seed, SEEDS, save
from benchmarks.private_move_prior.inventory import sha
from research.move_prior.model import MovePrior


def synthetic_export(root):
    export = root / 'export'; export.mkdir(parents=True)
    specs = [('train', 2), ('train', 6), ('validation', 2), ('validation', 6)]
    specs += [('test-group' if i < 10 else 'test-family', 2) for i in range(20)]
    records = []
    for i, (split, count) in enumerate(specs):
        folder = export / f'game-{i:03d}'; folder.mkdir()
        file = folder / 'synthetic.npz'
        # Constant permitted inputs with a constant label: the optimizer should
        # learn this mapping. No historical or actual held-out game is opened.
        np.savez(file, features=np.zeros((count, 15, 8, 8), dtype=np.uint8),
            actions=np.tile(np.array([[[8, 16, 0], [9, 17, 0]]]), (count, 1, 1)),
            mask=np.ones((count, 2), dtype=bool), labels=np.zeros(count, dtype=np.int64),
            baseline=np.full((count, 2), .5), captures=np.arange(count) % 2 == 0)
        save(folder / 'record.json', dict(roles=[dict(file=file.name, sha256=sha(file))]))
        records.append(dict(id=f'synthetic-{i}', group=f'synthetic-{i}',
            family='synthetic-heldout' if split == 'test-family' else 'synthetic-main',
            split=split, decisions=count, directory=folder.name,
            recordSha256=sha(folder / 'record.json')))
    save(export / 'dataset.json', dict(records=records, syntheticOnly=True))
    save(root / 'gate.json', dict(passed=True, contracts=dict(passed=True),
        independentReview=dict(passed=True), datasetSha256=sha(export / 'dataset.json'),
        syntheticOnly=True, authenticPrivateData=False))


def run(output, deadline):
    output = Path(output); fixture = output / 'synthetic-data'
    synthetic_export(fixture)
    fitting = output / 'fitting'; fitting.mkdir()
    torch.set_num_threads(1); checks = []
    for seed in SEEDS:
        torch.manual_seed(seed); initial = MovePrior().cpu()
        train = Corpus(fixture, {'train'})
        initial_loss = game_mean_loss(train, predict(initial, train))
        receipt = fit_seed(fixture, fitting / str(seed), seed, deadline)
        selected = fitting / str(seed) / receipt['selected']['checkpoint']
        checkpoint = torch.load(selected, map_location='cpu', weights_only=True)
        reloaded = MovePrior().cpu(); reloaded.load_state_dict(checkpoint['state'], strict=True)
        final_loss = game_mean_loss(train, predict(reloaded, train))
        if not final_loss < initial_loss:
            raise ValueError('Actual optimizer/checkpoint reload did not improve the trivial task')
        if receipt['openedSplits'] != ['train', 'validation'] or receipt['testPredictions']:
            raise ValueError('Synthetic fitting crossed the held-out boundary')
        if not any(not torch.equal(initial.state_dict()[k], v) for k, v in reloaded.state_dict().items()):
            raise ValueError('No model parameters changed')
        checks.append(dict(seed=seed, initialLoss=initial_loss, reloadedLoss=final_loss,
            completedEpochs=len(receipt['epochs']), selectedEpoch=receipt['selected']['epoch'],
            checkpointSha256=sha(selected), parametersChanged=True))
    if time.monotonic() >= deadline:
        raise TimeoutError('Synthetic optimizer pipeline exceeded its fixed wall budget')
    result = evaluate(fixture, fitting, output / 'evaluation')
    if not result['predictionPassed'] or result['offlineValidityPassed']:
        raise ValueError('Synthetic evaluation failed or incorrectly certified deployment')
    if torch.cuda.is_initialized():
        raise ValueError('The CPU-only smoke initialized CUDA')
    return dict(passed=True, syntheticOnly=True, seeds=checks,
        syntheticEpochs=20, actualOptimizerSteps=20, historicalGamesOpened=0,
        historicalModelUpdates=0, cpuOnly=True, pipelineEvaluationPassed=True,
        offlineValidityPassed=False, playingCheckpoint=False, strengthEvidence=False)
