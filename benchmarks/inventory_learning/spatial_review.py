"""Replay cached likelihoods via uncached private constraints and audit draws."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.spatial_data import ARMS,load_games,read,save,sha,metric
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.review import samples
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.review import bootstrap
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.joint_belief import Constraints


from benchmarks.inventory_learning.budget_review import likelihood as base_likelihood, extra_sample_metrics
from benchmarks.inventory_learning.spatial_data import make_model, modes, mapped_arm


def assess(plan,output):
    setup();folder=ROOT/plan['output'];index=read(ROOT/plan['dataIndex'])
    fit_pins={s['path']:s['sha256'] for r in index['games'] if r['split']=='fit' for s in r['streams']}
    dev,dev_pins=load_games(plan,'development');sealed=read(folder/'sealed-models.json')
    models={}
    for seed in plan['fit']['seeds']:
        initials=[]
        for arm in ARMS:
            key=f'{arm}-{seed}';fit=read(folder/key/'result.json')
            assert fit['openedDataFiles']==fit_pins and fit['developmentFilesOpened']==0
            assert fit['selectionRule']=='fixed-final-epoch' and len(fit['epochs'])==plan['fit']['epochs']
            assert sealed[key]==fit['selected']==fit['epochs'][-1]
            for epoch in fit['epochs']:assert sha(ROOT/epoch['checkpoint'])==epoch['sha256']
            assert sha(folder/key/'initial.pt')==fit['initialSha256']
            initials.append(torch.load(folder/key/'initial.pt',map_location='cpu',weights_only=True))
            model=make_model(arm).eval()
            checkpoint=torch.load(ROOT/sealed[key]['checkpoint'],map_location='cpu',weights_only=True)
            assert checkpoint['modes']==fit['modes']==modes(arm)
            model.load_state_dict(checkpoint['state'])
            ef=folder/('evaluate-'+key);result=read(ef/'result.json')
            assert result['selected']==sealed[key] and result['openedDataFiles']==dev_pins and result['modes']==modes(arm)
            expected=read(ef/'development-likelihoods.json');draws=read(ef/'development-samples.json')
            a=base_likelihood(model,dev,expected,mapped_arm(arm))
            b=samples(dev,draws,ef,'raw' if arm=='raw' else 'inventory')
            extra_sample_metrics(dev,draws)
            assert result['postNll']==metric(expected)
            assert len(result['latency'])==plan['evaluation']['latencyContexts']*plan['evaluation']['latencyRepeats']
            assert result['latencyP95Seconds']==float(np.percentile([r['seconds'] for r in result['latency']],95))
            models[key]=dict(likelihood=a,samples=b,postNll=result['postNll'],latencyP95Seconds=result['latencyP95Seconds'])
            save(output/(key+'.json'),models[key])
        assert all(initials[0].keys()==x.keys() and all(torch.equal(initials[0][k],x[k]) for k in x) for x in initials[1:])
    spec=plan['evaluation'];comparisons={}
    for seed in plan['fit']['seeds']:
        cand=read(folder/f'evaluate-spatial-{seed}/development-likelihoods.json')
        ctrl=read(folder/f'evaluate-budget-{seed}/development-likelihoods.json')
        gain=bootstrap(cand,[r['values']['post'] for r in cand],[r['values']['post'] for r in ctrl],spec['bootstrapSeed'],spec['bootstrapDraws'])
        relative=gain['gain']/metric(ctrl)
        c=read(folder/f'evaluate-spatial-{seed}/development-samples.json');brier={}
        for arm in ('raw','budget'):
            r=read(folder/f'evaluate-{arm}-{seed}/development-samples.json')
            brier[arm]={f:bootstrap(c,[x['values'][f] for x in c],[x['values'][f] for x in r],spec['bootstrapSeed'],spec['bootstrapDraws']) for f in ('all','occupied','early','late')}
        gates=dict(likelihood=relative>=spec['minimumRelativeNllImprovement'],interval=gain['interval95'][0]>0,
            calibration=all(x[f]['gain']>=0 for x in brier.values() for f in ('all','occupied')),
            latency=models[f'spatial-{seed}']['latencyP95Seconds']<=spec['maximumCpuP95Seconds'])
        comparisons[str(seed)]=dict(passed=all(gates.values()),gates=gates,nll=gain,relativeNllImprovement=relative,brier=brier)
    save(output/'result.json',dict(integrityPassed=True,developmentGatePassed=all(x['passed'] for x in comparisons.values()),
        comparisons=comparisons,models=models,developmentOnly=True,freshGeneralizationEvidence=False,
        strengthEvidence=False,automaticGames=False,defaultChanged=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assess(read(a.plan),a.output)
