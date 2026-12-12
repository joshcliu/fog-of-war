"""Component parity and actual shared-parent composition before history scoring."""
from pathlib import Path
from benchmarks.submission_composition.study import read,save
from benchmarks.weighted_belief.study import generated,events
from benchmarks.proof_sampler_repair.study import fresh,index,draw,static,check
from benchmarks.proof_sampler_repair import reference as proof_ref
from benchmarks.proof_sampler_repair.source_contract import run as source_contract
from benchmarks.proof_sampler.native import Proposal
from benchmarks.carried_histories.native import Bank,project
from benchmarks.carried_histories.study import cloud,pump,check_cloud
from benchmarks.carried_histories import reference as bank_ref
from benchmarks.carried_histories.histories import preflight
from benchmarks.endpoint_first.histories import qualify_allocation
from benchmarks.persistent_bridge.study import ready
from benchmarks.persistent_bridge.native import Persistent
from referee import FowBoard

ROOT=Path(__file__).resolve().parents[2]


def interaction(plan,case,seed,sliced):
    cut=2 if case['side'] else 1; snapshots={};groups=[];carried=[];table={};trials=0
    with fresh(plan,case,1) as n:
        with Proposal(n,seed,True,plan['cacheBytes']) as sampler,Bank(n,seed+1) as bank:
            end=0
            for depth in (cut,len(case['events'])):
                for event in case['events'][end:depth]:n.append(**event)
                end=depth;n.advance(5.,work=17,schedule=5)
                records=[];pump(bank,sliced,records);carried.extend(records)
                for row in records:bank_ref.apply_record(table,row)
                # The exact parent advanced while the sampler had no in-flight
                # task. Synchronize before archiving the new source generation.
                sampler.advance(5.,work=1);index(sampler,snapshots)
                group=[]
                for _ in range(plan['interactionTrials']):
                    row,_,_=draw(sampler,snapshots,sliced);assert row is not None
                    assert bank.add(row);group.append(row)
                    if row['globalLogWeight'] is not None:
                        table[trials]=dict(id=trials,**{k:row[k] for k in ('fen','repetitions','depth','globalLogWeight')})
                    trials+=1
                groups.append(dict(depth=depth,rows=group));bank.compact()
            particles=bank.snapshot();bank_ref.compare(table,particles)
            return dict(groups=groups,carried=carried,snapshots=snapshots,proofs=sampler.proofs(),
                        removals=sampler.removals(),particles=particles,bank=bank.state(),sampler=sampler.state())


def qualify(plan,out):
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights'];checks=[]
    assert read(ROOT/plan['proofQualification'])['passed'] and read(ROOT/plan['bankQualification'])['passed']
    base=preflight(plan,out)
    allocation=qualify_allocation(plan,out/'bridge.so',5)
    accounting=source_contract(plan,out/'bridge.so','corrected');assert accounting['passed']
    for seed in plan['compositionSeeds']:
        game=generated(seed,4)
        for side in (True,False):
            ledger=events(game[:4 if side else 3],side)
            case=dict(fen=FowBoard().fen(),side=side,events=ledger)
            # Explicit default-off parity against the separately qualified parent.
            with fresh(plan,case,1) as n,fresh(plan,case,1,ROOT/plan['parentLibrary']) as old:
                for event in ledger:n.append(**event);old.append(**event)
                n.advance(5.,work=17,schedule=5);old.advance(5.,work=17,schedule=5)
                with Proposal(n,seed,False) as a,Persistent(old,seed) as b:
                    for _ in range(plan['parityTrials']):
                        ready(a,True);ready(b,True);assert a.take()==b.take()
            a=static(plan,case,1,seed,17,False,plan['cacheBytes'])
            frozen=dict(plan,output=str(Path(plan['proofLibrary']).parent))
            b=static(frozen,case,1,seed,17,False,plan['cacheBytes'])
            for key in ('rows','snapshots','proofs','removals','state','initial'):assert a[key]==b[key],key
            proof_check=check(a,case,1,odds,head,plan)
            a=cloud(plan,case,1,seed,True)
            b=cloud(dict(plan,output=str(Path(plan['bankLibrary']).parent)),case,1,seed,True)
            assert a==b
            bank_check=check_cloud(a,case,1,odds,head,plan)
            a=interaction(plan,case,seed,False);b=interaction(plan,case,seed,True);assert a==b
            proof_ref.audit_proofs(a['proofs'],case,1,odds,head)
            proof_ref.audit_removals(a['removals'],a['snapshots'],a['proofs'])
            for g in a['groups']:
                prefix=dict(case,events=ledger[:g['depth']])
                for row in g['rows']:proof_ref.verify(row,a['snapshots'],a['proofs'],a['removals'],prefix,1,odds,head)
            for row in a['carried']:bank_ref.check(row,case,1,odds,head)
            assert a['bank']['trials']==2*plan['interactionTrials']
            q=project(a['particles'],len(ledger),a['bank']['trials']);assert q['complete']
            save(out/f'composition-{seed}-{int(side)}.json',a)
            checks.append(dict(seed=seed,side=side,proof=proof_check,bank=bank_check,
                               carried=len(a['carried']),current=len(a['particles']),passed=True))
    result=dict(passed=True,base=base,allocation=allocation,sourceAccounting=accounting,checks=checks)
    save(out/'preflight.json',result)
    return result
