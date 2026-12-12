"""Two-source accounting regression: one live source and one certified zero."""
import math
from benchmarks.submission_composition.study import read,save
from benchmarks.proof_sampler_repair.study import ROOT,fresh,index,draw,ready,settle
from benchmarks.proof_sampler.native import Proposal
from benchmarks.proof_sampler_repair import reference as audit
from benchmarks.persistent_bridge.reference import check_partition
from benchmarks.weighted_belief.study import special


def run(plan,library,label):
    fen='7k/8/8/8/8/8/2P5/7K w - - 0 1'
    incompatible='7k/8/8/8/2P5/8/8/7K w - - 0 1'
    case=dict(fen=fen,side=True,events=special(fen,['c2c3'],True))
    evidence=[]
    for model in (0,1):
        for i in range(plan['conditionalTrials']):
            with fresh(plan,case,model,library) as n:
                n.add_seed(incompatible,1.)
                for event in case['events']:n.append(**event)
                with Proposal(n,plan['conditionalSeed']+10000*model+i,True,plan['cacheBytes']) as s:
                    snapshots={};index(s,snapshots);prime=[]
                    for _ in range(64):
                        row,_,_=draw(s,snapshots,False);assert row is not None;prime.append(row)
                        if s.proofs():break
                    assert len(s.proofs())==1 and not s.removals()
                    row,_,_=draw(s,snapshots,False);assert row is not None
                    evidence.append(dict(model=model,seed=i,prime=prime,row=row,snapshots=snapshots,proofs=s.proofs(),removals=s.removals()))
    mutations=[]
    if label=='corrected':
        for model in (0,1):
            selected=[r for r in evidence if r['model']==model and r['row']['weight']==0][:plan['deletionMutationCases']]
            assert len(selected)==plan['deletionMutationCases']
            for r in selected:
                a=mutation(plan,library,model,r['seed'],False)
                b=mutation(plan,library,model,r['seed'],True)
                assert a==b
                mutations.append(a)
    data=dict(case=case,incompatibleSeed=incompatible,records=evidence,mutations=mutations,label=label)
    save(ROOT/plan['output']/f'source-contract-{label}.json',data)
    return check(data,plan)


def check(data,plan):
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights'];case=data['case'];weights={0:[],1:[]}
    caches={0:{},1:{}}
    for r in data['records']:
        snaps={int(k):v for k,v in r['snapshots'].items()};m=r['model'];proofs=r['proofs'];removals=r['removals']
        assert len(proofs)==1
        audit.audit_proofs(proofs,case,m,odds,head,caches[m]);audit.audit_removals(removals,snaps,proofs)
        for snap in snaps.values():check_partition(snap,case,m,odds,head)
        for row in r['prime']:audit.verify(row,snaps,proofs,removals,case,m,odds,head,caches[m])
        assert r['prime'][-1]['weight']==0 and r['prime'][-1]['pruneCount']==0
        _,weight=audit.verify(r['row'],snaps,proofs,removals,case,m,odds,head,caches[m]);weights[m].append(weight)
    rows=[]
    for m,values in weights.items():
        assert len(values)==plan['conditionalTrials']
        tolerance=2*math.sqrt(math.log(2/plan['perCaseAlpha'])/(2*len(values)))
        mean=math.fsum(values)/len(values)
        outcomes=sorted({round(v,10) for v in values})
        rows.append(dict(model=m,mean=mean,target=1.,tolerance=tolerance,outcomes=outcomes,
                         passed=outcomes==[0.,2.] and abs(mean-1.)<=tolerance))
    if data['label']=='corrected':assert len(data['mutations'])==2*plan['deletionMutationCases']
    else:assert not data['mutations']
    for r in data['mutations']:
        c=r['case'];m=r['model'];snaps={int(k):v for k,v in r['snapshots'].items()}
        assert not r['removals'] and not r['state']['deferredSourceRemoval'] and r['state']['indexRebuilds']>0
        audit.audit_proofs(r['proofs'],c,m,odds,head)
        for snap in snaps.values():check_partition(snap,c,m,odds,head)
        for row in r['rows']:audit.verify(row,snaps,r['proofs'],r['removals'],c,m,odds,head)
        assert r['rows'][0]['weight']==0 and r['rows'][1]['weight']>0
    return dict(passed=all(r['passed'] for r in rows),models=rows,trials=len(data['records']),mutationCases=len(data['mutations']))


def mutation(plan,library,model,seed_index,sliced):
    fen='7k/8/8/8/8/8/2P5/7K w - - 0 1';bad='7k/8/8/8/2P5/8/8/7K w - - 0 1'
    case=dict(fen=fen,side=True,events=special(fen,['c2c3','h8g8'],True))
    with fresh(plan,case,model,library) as n:
        n.add_seed(bad,1.);n.append(**case['events'][0])
        with Proposal(n,plan['conditionalSeed']+10000*model+seed_index,True,plan['cacheBytes']) as s:
            snapshots={};index(s,snapshots)
            for _ in range(64):
                row,_,_=draw(s,snapshots,sliced);assert row is not None
                if s.proofs():break
            assert len(s.proofs())==1 and not s.removals()
            ready(s,sliced);assert s.state()['ready'] and s.state()['deferredSourceRemoval']
            n.append(**case['events'][1]);settle(n)
            assert s.take() is None,'stale zero publication escaped'
            ready(s,sliced);zero=s.take();assert zero['weight']==0
            assert not s.removals(),'old-index deletion applied after parent mutation'
            positive,_,_=draw(s,snapshots,sliced);assert positive and positive['weight']>0
            return dict(case=case,model=model,seed=seed_index,rows=[zero,positive],snapshots=snapshots,
                        proofs=s.proofs(),removals=s.removals(),state=s.state())
