"""Replay cached likelihoods via uncached private constraints and audit draws."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.budget_data import ARMS,load_games,read,save,sha,metric
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.review import samples
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.review import bootstrap
from research.selfplay.budget_belief import BudgetBelief
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.joint_belief import Constraints


@torch.no_grad()
def likelihood(model,games,expected,arm):
    maximum=0.;count=0
    assert [r['id'] for r in expected]==[r['id'] for r in games]
    for game,row in zip(games,expected):
        assert row['group']==game['group']
        for s,saved in zip(game['streams'],row['streams']):
            f=torch.tensor(s['features'],dtype=torch.float32)[:,None]
            h,z=model.sequence(f);ti=torch.tensor(s['decisions']);targets=torch.tensor(s['targets'])
            if arm=='raw':c=Constraints.from_private(f[ti,0],s['enemy_totals'][s['decisions']])
            else:c=InventoryConstraints(f[ti,0],facts_from_private(s,s['side']))
            values=model.log_prob(h[ti,0],z[ti,0],targets,c,use_budget=arm=='budget')
            hidden=(f[ti,0,12]==0).sum((1,2));nll=-values/hidden.clamp_min(1)
            assert saved['side']==s['side'] and saved['times']==ti.tolist()
            assert saved['valid']==(hidden>0).tolist()
            error=float(np.max(np.abs(nll.numpy()-np.asarray(saved['nll']))))
            assert error<2e-4
            maximum=max(maximum,error);count+=len(ti)
        for phase,lower in (('all',0),('post',24),('late',80)):
            xs=[]
            for s in row['streams']:
                x=[v for t,v,k in zip(s['times'],s['nll'],s['valid']) if k and t>=lower]
                if x:xs.append(float(np.mean(x)))
            assert row['values'][phase]==(float(np.mean(xs)) if xs else None)
    return dict(decisions=count,maximumDifference=maximum,uncachedBudgetReplay=True)


def extra_sample_metrics(games,rows):
    # All/occupied and every generated placement are checked by the preserved
    # independent inventory reviewer. Check the added order-specific slices here.
    for game,row in zip(games,rows):
        for stream,side in zip(game['streams'],row['streams']):
            for e in side['examples']:
                target=stream['targets'][e['index']]
                hidden=~stream['features'][e['ply'],12].ravel()
                positions=np.flatnonzero(hidden);half=len(positions)//2
                p=np.asarray(e['histogram'])/64
                # Equivalent Brier identity, rather than the evaluator formula.
                errors=(p*p).sum(1)-2*p[np.arange(64),target]+1
                for key,ids in (('early',positions[:half]),('late',positions[half:])):
                    for name,chosen in ((key,ids),('occupied_'+key,ids[target[ids]>0])):
                        value=float(errors[chosen].mean()) if len(chosen) else None
                        assert value is None and e['values'][name] is None or value is not None and abs(value-e['values'][name])<1e-12
        for field in ('early','late','occupied_early','occupied_late'):
            means=[]
            for side in row['streams']:
                xs=[e['values'][field] for e in side['examples'] if e['values'][field] is not None]
                if xs:means.append(float(np.mean(xs)))
            assert row['values'][field]==(float(np.mean(means)) if means else None)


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
            model=BudgetBelief().eval()
            model.load_state_dict(torch.load(ROOT/sealed[key]['checkpoint'],map_location='cpu',weights_only=True)['state'])
            ef=folder/('evaluate-'+key);result=read(ef/'result.json')
            assert result['selected']==sealed[key] and result['openedDataFiles']==dev_pins
            expected=read(ef/'development-likelihoods.json');draws=read(ef/'development-samples.json')
            a=likelihood(model,dev,expected,arm)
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
        cand=read(folder/f'evaluate-budget-{seed}/development-likelihoods.json')
        ctrl=read(folder/f'evaluate-inventory-{seed}/development-likelihoods.json')
        gain=bootstrap(cand,[r['values']['post'] for r in cand],[r['values']['post'] for r in ctrl],spec['bootstrapSeed'],spec['bootstrapDraws'])
        relative=gain['gain']/metric(ctrl)
        c=read(folder/f'evaluate-budget-{seed}/development-samples.json');brier={}
        for arm in ('raw','inventory'):
            r=read(folder/f'evaluate-{arm}-{seed}/development-samples.json')
            brier[arm]={f:bootstrap(c,[x['values'][f] for x in c],[x['values'][f] for x in r],spec['bootstrapSeed'],spec['bootstrapDraws']) for f in ('all','occupied','early','late')}
        gates=dict(likelihood=relative>=spec['minimumRelativeNllImprovement'],interval=gain['interval95'][0]>0,
            calibration=all(x[f]['gain']>=0 for x in brier.values() for f in ('all','occupied')),
            latency=models[f'budget-{seed}']['latencyP95Seconds']<=spec['maximumCpuP95Seconds'])
        comparisons[str(seed)]=dict(passed=all(gates.values()),gates=gates,nll=gain,relativeNllImprovement=relative,brier=brier)
    save(output/'result.json',dict(integrityPassed=True,developmentGatePassed=all(x['passed'] for x in comparisons.values()),
        comparisons=comparisons,models=models,developmentOnly=True,freshGeneralizationEvidence=False,
        strengthEvidence=False,automaticGames=False,defaultChanged=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assess(read(a.plan),a.output)
