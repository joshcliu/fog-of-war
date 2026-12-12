"""Registered full-controller checks for the exact native allocation reduction."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--mode');parser.add_argument('--index',type=int);parser.add_argument('--output',type=Path)
    args=parser.parse_args();plan=read(args.plan)
    if args.mode:
        try:
            import fow_rust.fow_rust as native
            import fow_chess.engine_v2 as engine
            import fow_chess.cfr.gt_cfr as solver
            import fow_bounded as runtime
            identity={str(Path(m.__file__).resolve()):sha(m.__file__) for m in (native,engine,solver,runtime)}
            assert all(plan['hashes'][str(Path(p).relative_to(ROOT))]==h for p,h in identity.items())
            save(args.output/'identity.json',identity)
            from benchmarks.misty_cfr_workspace.controller import probe
            result=probe(plan,args.index,args.mode,args.output)
            save(args.output/'result.json',result)
        except BaseException as error:
            save(args.output/'failure.json',dict(passed=False,error=repr(error)));raise
        return
    assert plan['status']=='registered' and read(ROOT/plan['priorReview'])['passed']
    with locked_job(args.plan) as job:
        base=dict(job.env);python=Path(job.runtime['pythonPath'])
        def stage(index,mode):
            native=ROOT/(plan['parentNative'] if mode=='parent' else plan['candidateNative'])
            job.env=dict(base,PYTHONPATH=os.pathsep.join(map(str,[native,ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
            label=f'case-{index}-{mode}'
            folder=job.run(label,[python,__file__,'--plan',args.plan.resolve(),'--mode',mode,
                                 '--index',str(index),'--output',job.out/label],plan['childSeconds'])
            result=read(folder/'result.json');assert result['passed'];return result
        paired=[]
        for i in range(len(plan['cases'])):
            parent=stage(i,'parent')
            order=('off','on') if i%2==0 else ('on','off')
            result={mode:stage(i,mode) for mode in order}
            assert parent['fingerprints']==result['off']['fingerprints']==result['on']['fingerprints'], 'Fixed-work controller output differs'
            for turn,(old,new) in enumerate(zip(result['off']['measures'],result['on']['measures'])):
                assert old['calls']==new['calls'] and old['iterations']==new['iterations']
                paired.append(dict(index=i,turn=turn,passSpeedup=old['passSeconds']/new['passSeconds'],
                                   turnSpeedup=old['decisionSeconds']/new['decisionSeconds']))
        cancellations=[]
        for i in (0,1):
            one=stage(i,'one');cancel=stage(i,'checkpoint-cancel');early=stage(i,'root-cancel')
            assert one['fingerprints']==cancel['fingerprints'], 'Cancellation lost the completed policy'
            cancellations.append(dict(index=i,completedPolicyRetained=True,earlyEmergencyExplicit=True))
        timed=[]
        for i in range(len(plan['cases'])):
            order=('timed-off','timed-on') if i%2==0 else ('timed-on','timed-off')
            result={mode:stage(i,mode) for mode in order}
            timed.append(dict(index=i,off=result['timed-off']['measures'][0],on=result['timed-on']['measures'][0],
                              moveChanged=result['timed-off']['fingerprints'][0]['move']!=result['timed-on']['fingerprints'][0]['move']))
        speed=math.exp(statistics.mean(math.log(r['passSpeedup']) for r in paired))
        turn=statistics.median(r['turnSpeedup'] for r in paired)
        useful=speed>=plan['minimumPassSpeedup'] and turn>=plan['minimumMedianTurnSpeedup']
        save(job.out/'gate.json',dict(completed=True,integrityPassed=True,passed=useful,
            fixedWorkExact=True,pairedTurns=paired,geometricPassSpeedup=speed,medianTurnSpeedup=turn,
            cancellationChecks=cancellations,timedQueries=timed,newGames=0,strengthEvidence=False,
            defaultChanged=False,linuxValidated=False,preparationOutsideDecisionBudget=True,
            next='Only a complete useful pass permits separate wire safety; inspect fixed-clock bottlenecks before any strength screen.',
            results={str(p.relative_to(job.out)):sha(p) for p in job.out.rglob('result.json')}))


if __name__=='__main__': main()
