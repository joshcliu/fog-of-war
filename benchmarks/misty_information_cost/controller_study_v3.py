"""Sequential, locked full-search-turn integration diagnostic; no new games."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['overlay','prepare','contracts','probe'])
    p.add_argument('--mode');p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            if a.stage=='overlay':
                from benchmarks.misty_information_cost.controller_build_v2 import prepare
                result=dict(passed=True,changed=prepare(plan))
            else:
                from benchmarks.misty_information_cost import controller_probe as checks
                if a.stage=='prepare':checks.prepare(plan,a.output);result=dict(passed=True)
                elif a.stage=='contracts':result=checks.contracts()
                else:result=checks.probe(plan,a.index,a.mode,a.output)
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    assert read(ROOT/plan['priorGate'])['passed']
    with locked_job(a.plan) as job:
        python=Path(job.runtime['pythonPath']);base=dict(job.env);pins={}
        def stage(label,kind,mode='off',index=None):
            source=ROOT/(plan['source'] if mode=='parent' else plan['build']+'/source')
            job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],source/'src',ROOT])))
            for path,h in pins.items():assert sha(path)==h
            cmd=[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,'--mode',mode,'--output',job.out/label]
            if index is not None:cmd+=['--index',index]
            folder=job.run(label,cmd,plan['childSeconds'])
            for path,h in pins.items():assert sha(path)==h
            result=read(folder/'result.json');assert result['passed'];return result
        stage('overlay','overlay')
        pins={str(f):sha(f) for f in (ROOT/plan['build']/'source').rglob('*')
              if f.is_file() and '__pycache__' not in f.parts}
        save(job.out/'candidate-manifest.json',dict(hashes=pins,nativeManifest=plan['nativeManifest'],
             nativeManifestSha256=sha(ROOT/plan['nativeManifest']),protocolSha256=sha(a.plan),defaultEnabled=False))
        stage('contracts','contracts')
        # Preparation outputs private-only files into the study root for probes.
        job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT])))
        job.run('prepare',[python,__file__,'--plan',a.plan.resolve(),'--stage','prepare','--output',job.out],plan['childSeconds'])
        seal=read(job.out/'private-seal.json');assert len(seal['cases'])==8 and not seal['skipped']
        rows=[];useful=[]
        for index in range(8):
            parent=stage(f'case-{index}-parent','probe','parent',index)
            off=stage(f'case-{index}-off','probe','off',index)
            assert parent['fingerprints']==off['fingerprints'],'Two-turn default-off parity failed'
            on=stage(f'case-{index}-on','probe','on',index)
            changes=[]
            for turn,(left,right,s) in enumerate(zip(off['fingerprints'],on['fingerprints'],on['states'])):
                assert left['roots']==right['roots'] and left['endpoint']==right['endpoint'] and left['digest']==right['digest']
                difference=sum(abs(left['policy'].get(k,0)-right['policy'].get(k,0)) for k in set(left['policy'])|set(right['policy']))
                costs=list(s['actionCosts'].values()) if s else []
                spread=max(costs)-min(costs) if costs else 0.
                changes.append(dict(turn=turn,policyL1=difference,moveChanged=left['move']!=right['move'],costSpread=spread))
                if spread>=plan['minimumSpread'] and difference>=plan['minimumPolicyL1']:useful.append([index,turn])
            rows.append(dict(index=index,id=on['id'],changes=changes))
        injections=[]
        for index in (0,1):
            one=stage(f'one-{index}','probe','one',index)
            zero=stage(f'zero-{index}','probe','zero',index)
            assert one['fingerprints']==zero['fingerprints'],'Zero-cost batch-order parity failed'
            on_one=stage(f'on-one-{index}','probe','on-one',index)
            cancelled=stage(f'checkpoint-cancel-{index}','probe','checkpoint-cancel',index)
            assert on_one['fingerprints']==cancelled['fingerprints'],'Completed priced policy was not retained'
            early=stage(f'root-cancel-{index}','probe','root-cancel',index)
            injections.append(dict(index=index,zeroCostParity=True,checkpointRetained=True,noPartialPricing=True))
        save(job.out/'gate.json',dict(passed=len(useful)>=1,integrityPassed=True,defaultOffTwoTurnParity=True,
             cases=rows,useful=useful,injections=injections,coefficient=10_000_000,
             preparationOutsideDecisionBudget=True,fullUnpreparedBeliefTimingTested=False,
             nativeManifestSha256=sha(ROOT/plan['nativeManifest']),newGames=0,strengthEvidence=False,
             defaultChanged=False,automaticGames=False,
             next='If useful, separately register short wire safety and a strength screen; otherwise preserve negative mechanism result.'))


if __name__=='__main__':main()
