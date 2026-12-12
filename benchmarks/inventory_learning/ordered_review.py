"""Reconstruct fixed-order model evidence using uncached private scoring."""
import argparse,hashlib,math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.review import bootstrap
from benchmarks.inventory_learning.ordered_data import ARMS,read,save,sha,load_games
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.review import samples
from benchmarks.inventory_learning.budget_review import extra_sample_metrics
from research.selfplay.ordered_belief import OrderedBudgetBelief,FORWARD,REVERSE
from research.selfplay.ordered_inventory import OrderedInventory
from research.selfplay.joint_belief import JointBelief,Constraints


@torch.no_grad()
def likelihood(model,games,rows,arm):
    assert [(g['id'],g['group']) for g in games]==[(g['id'],g['group']) for g in rows]
    maximum=0.;decisions=0
    for g,row in zip(games,rows):
        for s,saved in zip(g['streams'],row['streams']):
            assert s['side']==saved['side'] and s['decisions'].tolist()==saved['times']
            f=torch.tensor(s['features'],dtype=torch.float32)[:,None];h,z=model.sequence(f);steps=s['decisions'];target=torch.tensor(s['targets'],dtype=torch.long)
            facts=facts_from_private(s,s['side']);f=f[steps,0];h,z=h[steps,0],z[steps,0]
            if arm=='raw':
                masks=Constraints.from_private(f,s['enemy_totals'][steps]).masks(target)
                logits=JointBelief.teacher_logits(model,h,z,target)
                ll=logits.masked_fill(~masks,-torch.inf).log_softmax(-1).gather(2,target[:,:,None]).squeeze(-1).sum(-1)
            elif arm=='forward':ll=model.log_prob(h,z,target,OrderedInventory(f,facts,FORWARD))
            else:
                parts=[model.log_prob(h,z,target,OrderedInventory(f,facts,o)) for o in (FORWARD,REVERSE)]
                ll=torch.logsumexp(torch.stack(parts),0)-math.log(2.)
            hidden=(f[:,12]==0).sum((1,2));values=(-ll/hidden.clamp_min(1)).numpy()
            assert np.array_equal((hidden>0).numpy(),saved['valid'])
            error=float(np.max(np.abs(values-np.asarray(saved['nll']))));maximum=max(maximum,error);assert error<=2e-5
            decisions+=len(values)
        for field,lower in (('all',0),('post',24),('late',80)):
            means=[]
            for saved in row['streams']:
                xs=[v for v,t,k in zip(saved['nll'],saved['times'],saved['valid']) if k and t>=lower]
                if xs:means.append(float(np.mean(xs)))
            expected=float(np.mean(means)) if means else None
            assert row['values'][field]==expected
    return dict(decisions=decisions,maxCacheDifference=maximum,uncachedPrivateScoring=True)


def review(plan,output):
    setup();folder=ROOT/plan['output'];index=read(ROOT/plan['dataIndex']);dev,devpins=load_games(plan,'development')
    fitpins={s['path']:s['sha256'] for r in index['games'] if r['split']=='fit' for s in r['streams']}
    groups={name:{r['group'] for r in index['games'] if r['split']==name} for name in ('fit','development')}
    assert not groups['fit']&groups['development'] and all(r['originalSplit']=='train' for r in index['games'])
    fit_sizes={}
    for row in index['games']:
        if row['split']!='fit':continue
        count=0
        for item in row['streams']:
            with np.load(ROOT/item['path'],allow_pickle=False) as data:count+=len(data['decisions'])
        fit_sizes[row['id']]=count
    sealed=read(folder/'sealed-models.json');models={}
    for seed in plan['fit']['seeds']:
        initials=[]
        for arm in ARMS:
            name=f'{arm}-{seed}';fitdir=folder/name;fit=read(fitdir/'result.json')
            assert fit['openedDataFiles']==fitpins and fit['developmentFilesOpened']==0 and fit['selectionRule']=='fixed-final-epoch'
            assert [r['epoch'] for r in fit['epochs']]==list(range(1,plan['fit']['epochs']+1))
            assert fit['selected']==fit['epochs'][-1]==sealed[name]
            for epoch in fit['epochs']:
                assert sha(ROOT/epoch['checkpoint'])==epoch['sha256']
                expected_games=[0,0];expected_decisions=[0,0]
                for row in index['games']:
                    if row['split']!='fit':continue
                    d=(int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16)+epoch['epoch'])%2 if arm=='mixture' else 0
                    expected_games[d]+=1
                    expected_decisions[d]+=fit_sizes[row['id']]
                assert epoch['directionGameCounts']==expected_games and epoch['directionDecisionCounts']==expected_decisions
                assert epoch['optimizerSteps']==math.ceil(sum(expected_games)/plan['fit']['batchGames'])
            assert sha(fitdir/'initial.pt')==fit['initialSha256'];initials.append(torch.load(fitdir/'initial.pt',map_location='cpu',weights_only=True))
            ckpt=torch.load(ROOT/sealed[name]['checkpoint'],map_location='cpu',weights_only=True)
            assert (ckpt['arm'],ckpt['seed'],ckpt['epoch'])==(arm,seed,plan['fit']['epochs'])
            model=OrderedBudgetBelief().eval();model.load_state_dict(ckpt['state'])
            ef=folder/('evaluate-'+name);result=read(ef/'result.json');assert result['selected']==sealed[name] and result['openedDataFiles']==devpins
            ll=read(ef/'development-likelihoods.json');draws=read(ef/'development-samples.json')
            a=likelihood(model,dev,ll,arm);b=samples(dev,draws,ef,'raw' if arm=='raw' else 'inventory');extra_sample_metrics(dev,draws)
            assert result['postNll']==float(np.mean([r['values']['post'] for r in ll if r['values']['post'] is not None]))
            assert result['drawsSha256']==sha(ef/'draws.npz')
            assert result['invalidInventories']==sum(e['invalidInventories'] for r in draws for s in r['streams'] for e in s['examples'])
            assert len(result['latency'])==plan['evaluation']['latencyContexts']*plan['evaluation']['latencyRepeats']
            assert result['latencyP95Seconds']==float(np.percentile([r['seconds'] for r in result['latency']],95))
            models[name]=dict(likelihood=a,samples=b,postNll=result['postNll'],invalidInventories=result['invalidInventories'],latencyP95Seconds=result['latencyP95Seconds'])
            save(output/(name+'.json'),models[name])
        assert all(x.keys()==initials[0].keys() and all(torch.equal(x[k],initials[0][k]) for k in x) for x in initials[1:])
    comparisons={};spec=plan['evaluation']
    def compare(left,right,field):
        assert [(r['id'],r['group']) for r in left]==[(r['id'],r['group']) for r in right]
        return bootstrap(left,[r['values'][field] for r in left],[r['values'][field] for r in right],spec['bootstrapSeed'],spec['bootstrapDraws'])
    for seed in plan['fit']['seeds']:
        cf=folder/f'evaluate-mixture-{seed}';candidate=read(cf/'development-samples.json');brier={}
        for arm in ('raw','forward'):
            control=read(folder/f'evaluate-{arm}-{seed}'/'development-samples.json')
            brier[arm]={field:compare(candidate,control,field) for field in ('all','occupied','early','late')}
        nll=compare(read(cf/'development-likelihoods.json'),read(folder/f'evaluate-forward-{seed}'/'development-likelihoods.json'),'post')
        forward=read(folder/f'evaluate-forward-{seed}'/'development-samples.json')
        baseline=float(np.mean([r['values']['all'] for r in forward if r['values']['all'] is not None]))
        relative=brier['forward']['all']['gain']/baseline
        gates=dict(locationGain=relative>=spec['minimumRelativeBrierImprovement'] and brier['forward']['all']['interval95'][0]>0,
            calibration=all(brier[a][f]['gain']>=0 for a in ('raw','forward') for f in ('all','occupied')),
            likelihood=nll['gain']>=0,inventory=models[f'mixture-{seed}']['invalidInventories']==0,
            latency=models[f'mixture-{seed}']['latencyP95Seconds']<=spec['maximumCpuP95Seconds'])
        comparisons[str(seed)]=dict(passed=all(gates.values()),gates=gates,brier=brier,nll=nll,relativeBrierImprovement=relative)
    save(output/'result.json',dict(integrityPassed=True,developmentGatePassed=all(x['passed'] for x in comparisons.values()),models=models,comparisons=comparisons,developmentOnly=True,freshGeneralizationEvidence=False,automaticGames=False,modelIntegration=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();review(read(a.plan),a.output)
