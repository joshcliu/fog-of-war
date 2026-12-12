"""Independent controller gate for exact belief-filter predicate reordering."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
def read(p):return json.loads(Path(p).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--kind',choices=('fixed','timed'));p.add_argument('--index',type=int)
    p.add_argument('--mode');p.add_argument('--repeat',type=int,default=0);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.mode:
        try:
            import fow_rust.fow_rust as native
            import fow_chess.engine_v2 as engine
            import fow_chess.cfr.gt_cfr as solver
            import fow_bounded as runtime
            identity={str(Path(m.__file__).resolve()):sha(m.__file__) for m in (native,engine,solver,runtime)}
            for path,h in identity.items():assert h==plan['hashes'][str(Path(path).relative_to(ROOT))]
            save(a.output/'identity.json',identity)
            from benchmarks.misty_observation_order.controller import probe
            save(a.output/'result.json',probe(plan,a.kind,a.index,a.mode,a.repeat,a.output))
        except BaseException as error:
            save(a.output/'failure.json',dict(passed=False,error=repr(error)));raise
        return
    assert plan['status']=='registered' and read(ROOT/plan['priorReview'])['gatePassed']
    with locked_job(a.plan) as job:
        base=dict(job.env);python=Path(job.runtime['pythonPath'])
        def stage(kind,index,mode,repeat=0):
            native=ROOT/plan['parentNative' if mode=='parent' else 'candidateNative']
            job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[native,ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
            label=f'{kind}-{index}-{repeat}-{mode}'
            folder=job.run(label,[python,__file__,'--plan',a.plan.resolve(),'--kind',kind,'--index',index,
                '--mode',mode,'--repeat',repeat,'--output',job.out/label],plan['childSeconds'])
            result=read(folder/'result.json');assert result['passed'];return result
        for i in range(len(plan['fixedCases'])):
            rows={m:stage('fixed',i,m) for m in ('parent','off','on')}
            assert rows['parent']['before']==rows['off']['before']==rows['on']['before']
            assert rows['parent']['fingerprint']==rows['off']['fingerprint']==rows['on']['fingerprint']
        for i in (0,1):
            one=stage('fixed',i,'one');cancel=stage('fixed',i,'checkpoint-cancel');stage('fixed',i,'root-cancel')
            # Interrupted source label differs, but published move/policy and all search statistics must agree.
            for key in ('move','roots','iterations','treeNodes','policy','actionValues','rng','snapshot','risk'):
                assert one['fingerprint'][key]==cancel['fingerprint'][key],key
        pairs=[]
        for i in range(len(plan['timedCases'])):
            for repeat in range(plan['timedRepeats']):
                order=('off','on') if (i+repeat)%2==0 else ('on','off')
                rows={m:stage('timed',i,m,repeat) for m in order};off,on=rows['off'],rows['on']
                assert off['before']==on['before'],'Different initial belief work'
                eligible=min(off['workUnits'],on['workUnits'])>=plan['minimumTimedWork']
                ratio=(on['workUnits']/on['beliefSeconds'])/(off['workUnits']/off['beliefSeconds']) if eligible else None
                pairs.append(dict(index=i,repeat=repeat,eligible=eligible,workRateRatio=ratio,
                    offWork=off['workUnits'],onWork=on['workUnits'],offBeliefSeconds=off['beliefSeconds'],onBeliefSeconds=on['beliefSeconds'],
                    offEmergency=off['emergency'],onEmergency=on['emergency'],offWorlds=off['currentWorlds'],onWorlds=on['currentWorlds']))
        eligible=[r for r in pairs if r['eligible']]
        speed=math.exp(statistics.mean(math.log(r['workRateRatio']) for r in eligible)) if eligible else None
        availability=all(not(r['offWorlds']>0 and r['onWorlds']==0) for r in pairs)
        useful=len(eligible)>=plan['minimumEligiblePairs'] and speed>=plan['minimumWorkRateSpeedup'] and availability
        save(job.out/'gate.json',dict(completed=True,integrityPassed=True,defaultOffParity=True,
            fixedWorkControllerExact=True,cancellationPairs=2,timedPairs=pairs,eligiblePairs=len(eligible),
            geometricWorkRateSpeedup=speed,noAvailabilityRegression=availability,passed=useful,
            newGames=0,strengthEvidence=False,linuxValidated=False,defaultChanged=False,
            limitations='Private history prepared with equal fixed work outside turn timer; forced historical continuations, not live games or unchanged lifetime compute.',
            results={str(p.relative_to(job.out)):sha(p) for p in job.out.rglob('result.json')}))


if __name__=='__main__':main()
