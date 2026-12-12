"""Registered feasibility gate before implementing a partial refinement backend."""
import argparse
import json
import os
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--mode');parser.add_argument('--index',type=int);parser.add_argument('--output',type=Path)
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    if args.mode:
        try:
            import fow_rust.fow_rust as native
            import fow_chess.cfr.gt_cfr as solver
            import fow_bounded as runtime
            identity={str(Path(m.__file__).resolve().relative_to(ROOT)):sha(m.__file__)
                      for m in (native,solver,runtime)}
            assert all(plan['hashes'][p]==h for p,h in identity.items())
            save(args.output/'identity.json',identity)
            from benchmarks.misty_partial_refinement.probe import contracts,probe
            result=contracts(plan['contractSeed']) if args.mode=='contracts' else probe(plan,args.index,args.output)
            save(args.output/'result.json',result)
        except BaseException as error:
            save(args.output/'failure.json',dict(passed=False,error=repr(error)));raise
        return
    assert plan['status']=='registered'
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
        python=Path(job.runtime['pythonPath'])
        def stage(label,mode,index=None):
            command=[python,__file__,'--plan',args.plan.resolve(),'--mode',mode,'--output',job.out/label]
            if index is not None:command+=['--index',str(index)]
            folder=job.run(label,command,plan['childSeconds'])
            result=json.loads((folder/'result.json').read_text());assert result['passed'];return result
        c=stage('contracts','contracts');rows=[]
        for i in range(len(plan['cases'])):
            r=stage(f'case-{i}','private',i)
            rows.append({k:v for k,v in r.items() if k not in ('fullRegrets','partialRegrets','rootMoments','reconstructedRootMoments','rootInfos')})
        useful=sum(r['visitReduction']>=plan['minimumVisitReduction'] for r in rows)>=plan['minimumUsefulCases']
        save(job.out/'gate.json',dict(completed=True,integrityPassed=True,passed=useful,
            cases=rows,contracts=len(c['cases']),medianVisitReduction=statistics.median(r['visitReduction'] for r in rows),
            nodeVisitsAreNotTimings=True,nonRootExpansionStatsEquivalent=False,
            candidateImplemented=False,defaultChanged=False,newGames=0,strengthEvidence=False,
            next='Only a useful result permits an isolated native refinement-only backend. Preserve root values and PCFR+ predictor resets; prohibit expansion afterward. Separate exact/controller/timing gates remain.'))


if __name__=='__main__':main()
