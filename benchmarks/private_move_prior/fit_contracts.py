"""Synthetic scoring/selection/loader contracts; no historical fitting."""
import copy
import json
from pathlib import Path
import tempfile

import numpy as np
import torch

from benchmarks.private_move_prior.dataset import Corpus, game_mean_loss
from benchmarks.private_move_prior.evaluate import sealed_models
from benchmarks.private_move_prior.fit import SEEDS, SETTINGS, save
from benchmarks.private_move_prior.inventory import sha
from benchmarks.private_move_prior.metrics import probability_metrics, summarize, paired_gain, prediction_gate


def rejects(function):
    try:
        function()
    except (ValueError,FileNotFoundError):
        return
    raise AssertionError('Expected a fail-closed rejection')


def write(path, value):
    Path(path).write_text(json.dumps(value,indent=2)+'\n')


def toy_export(root):
    """One long and one short game plus inaccessible held-out arrays."""
    export = root/'export'; export.mkdir()
    records = []
    for index,(split,count) in enumerate([('train',2),('train',6),('test-family',2)]):
        folder = export/f'game-{index}'; folder.mkdir()
        file = folder/'white.npz'
        np.savez(file,features=np.zeros((count,15,8,8),dtype=np.uint8),
                 actions=np.tile(np.array([[[0,1,0],[0,2,0]]]),(count,1,1)),
                 mask=np.ones((count,2),dtype=bool),labels=np.zeros(count,dtype=np.int64),
                 baseline=np.full((count,2),.5),captures=np.zeros(count,dtype=bool))
        record = dict(roles=[dict(file=file.name,sha256=sha(file))])
        write(folder/'record.json',record)
        records.append(dict(directory=folder.name,recordSha256=sha(folder/'record.json'),
                            id=str(index),group=str(index),family='toy',split=split,decisions=count))
    write(export/'dataset.json',dict(records=records))
    digest = sha(export/'dataset.json')
    write(root/'gate.json',dict(passed=True,contracts=dict(passed=True),
                               independentReview=dict(passed=True),datasetSha256=digest))
    # Training must not open or validate the test arrays as a side effect.
    (export/'game-2/white.npz').unlink()
    return digest


def run():
    p = probability_metrics([.25]*4,2)
    assert p['top1']==.25 and p['top5']==1 and abs(p['brier']-.75)<1e-12
    q = probability_metrics([.8,.1,.1],1)
    assert q['top1']==0 and q['top5']==1
    rejects(lambda:probability_metrics([.4,.4],0))
    rejects(lambda:probability_metrics([1.,0.],0))
    rejects(lambda:probability_metrics([float('nan')],0))
    # Equal games, rather than equal plies: duplicating a long game's rows must
    # leave the aggregate loss unchanged.
    a = dict(game='short',group='g1',decision=0,split='test-group',family='a',capture=True,
             **probability_metrics([.8,.2],0))
    b = dict(game='long',group='g2',decision=0,split='test-family',family='b',capture=False,
             **probability_metrics([.2,.8],0))
    assert abs(summarize([a,b])['loss']-summarize([a]+[b]*9)['loss'])<1e-12
    candidate = []; base = []
    for group in range(20):
        for game in range(1 if group<10 else 2):
            for capture in (False,True):
                meta = dict(game=f'{group}-{game}',group=str(group),decision=int(capture),
                            split='test-group' if group<10 else 'test-family',
                            family='a' if group<10 else 'b',capture=capture)
                candidate.append(dict(meta,**probability_metrics([.8,.2],0)))
                base.append(dict(meta,**probability_metrics([.5,.5],0)))
    gain = paired_gain(candidate,base)
    assert gain['groups']==20 and gain['paired95'][0]>0
    assert prediction_gate(candidate,{'uniform':base,'native':base})['passed']
    assert not prediction_gate(base,{'uniform':base,'native':base})['passed']
    # Strong aggregate results cannot hide a quiet-move regression.
    harmed = [dict(r,**probability_metrics([.4,.6],0)) if not r['capture'] else r for r in candidate]
    assert paired_gain(harmed,base)['relativeGain']>.05
    assert not prediction_gate(harmed,{'uniform':base,'native':base})['passed']
    rejects(lambda:paired_gain(candidate,list(reversed(base))))
    with tempfile.TemporaryDirectory(prefix='private-prior-contract-') as temp:
        root = Path(temp); digest = toy_export(root)
        corpus = Corpus(root,{'train'})
        assert len(corpus)==8 and len(corpus.games)==2
        assert np.isclose(corpus.weights[:2].sum(),corpus.weights[2:].sum())
        assert all('game-2' not in path for path in corpus.opened)
        rejects(lambda:Corpus(root,{'train','test-family'}))
        rejects(lambda:Corpus(root,{'test-family'}))
        predictions = [np.array([.8,.2])]*2+[np.array([.2,.8])]*6
        assert abs(game_mean_loss(corpus,predictions)-(-np.log(.8)-np.log(.2))/2)<1e-12
        fitting = root/'fit'; fitting.mkdir()
        for seed in SEEDS:
            directory = fitting/str(seed); directory.mkdir(); epochs = []
            for epoch in range(1,11):
                file = directory/f'epoch-{epoch:02d}.pt'; file.write_bytes(f'{seed}/{epoch}'.encode())
                epochs.append(dict(epoch=epoch,trainLoss=.5,validationLoss=float(abs(epoch-3)),
                                   checkpoint=file.name,sha256=sha(file)))
            receipt = dict(completed=True,seed=seed,settings=SETTINGS,datasetSha256=digest,
                           openedSplits=['train','validation'],testPredictions=0,
                           epochs=epochs,selected=epochs[2])
            save(directory/'receipt.json',receipt)
        selected = sealed_models(fitting,digest)
        assert len(selected)==2 and all(r['epoch']==3 for r in selected)
        path = fitting/str(SEEDS[1])/'receipt.json'; saved = json.loads(path.read_text())
        changed = copy.deepcopy(saved); changed['selected']=changed['epochs'][-1]; write(path,changed)
        rejects(lambda:sealed_models(fitting,digest))
        changed = copy.deepcopy(saved); changed['testPredictions']=1; write(path,changed)
        rejects(lambda:sealed_models(fitting,digest))
        write(path,saved); (fitting/str(SEEDS[1])/'epoch-01.pt').write_bytes(b'changed')
        rejects(lambda:sealed_models(fitting,digest))
        assert not torch.cuda.is_initialized()
    return dict(passed=True,syntheticOnly=True,historicalModelUpdates=0,
                uniformTieNeutral=True,gameEqualWeighting=True,groupBootstrap=True,
                quietRegressionRejected=True,testArraysNeverOpenedByFitter=True,
                bothSeedsAndAllEpochsRequired=True,validationOnlySelection=True,
                changedCheckpointsRejected=True,strengthEvidence=False)
