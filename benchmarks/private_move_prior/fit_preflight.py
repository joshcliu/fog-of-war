"""Self-locked synthetic checks for fitting/evaluation boundaries; no fitting."""
import argparse
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.private_move_prior.inventory import read, sha
from benchmarks.private_move_prior.qualify import identity
from benchmarks.misty_reachability.local import locked_job, save


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--contracts',action='store_true'); parser.add_argument('--output',type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if plan['status']!='registered' or plan['purpose']!='synthetic-fitting-contracts':
        raise ValueError('A registered synthetic-only qualification is required')
    if args.contracts:
        identity(plan,args.output)
        from benchmarks.private_move_prior.fit_contracts import run
        save(args.output/'result.json',run())
        return
    if sys.platform!='darwin':
        raise ValueError('Local contract runtime only; Linux qualification is separate')
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join([str(ROOT),str(ROOT/'vendor/mit-starter')]),
                       OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
        for name in plan['hashes']:
            if name.startswith('research/'):
                path = job.out/'source-snapshot'/name; path.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/name,path)
        folder = job.run('contracts',[sys.executable,__file__,'--plan',args.plan.resolve(),
                                     '--contracts','--output',job.out/'contracts'],120)
        result = read(folder/'result.json')
        if not result['passed']:
            raise ValueError('Synthetic contract gate failed')
        save(job.out/'gate.json',dict(result,protocolSha256=sha(args.plan),
            historicalFitting=False,linuxQualified=False,automaticTraining=False,automaticGames=False))
        job.record(qualified=True,historicalFitting=False)


if __name__=='__main__':
    main()
