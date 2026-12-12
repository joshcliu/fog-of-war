"""Run the same synthetic qualification with the aggregation-deadline repair."""
import argparse
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--child', action='store_true'); parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    from benchmarks.private_move_prior.inventory import read, sha
    from benchmarks.private_move_prior.qualify import identity
    from benchmarks.misty_reachability.local import locked_job, save
    plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['purpose'] == 'synthetic-observation-forecast-contracts'
    assert plan['aggregationDeadlineRepair'] and sys.platform == 'darwin'
    if args.child:
        identity(plan, args.output)
        from benchmarks.private_move_prior.forecast_contracts_v2 import run
        save(args.output/'result.json', run(ROOT/plan['nativePolicy'], args.output))
        return
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT/'vendor/mit-starter')]),
                       OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
        for name in plan['hashes']:
            if name.startswith('research/'):
                target = job.out/'source-snapshot'/name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT/name, target)
        folder = job.run('contracts', [sys.executable, __file__, '--plan', args.plan.resolve(),
                                      '--child', '--output', job.out/'contracts'], 120)
        result = read(folder/'result.json'); assert result['passed'] and result['aggregationDeadlineRepaired']
        save(job.out/'gate.json', dict(result, protocolSha256=sha(args.plan),
            cpuLatencyQualified=False, historicalTransferPassed=False, automaticGames=False,
            modelIntegrated=False, defaultChanged=False))


if __name__ == '__main__':
    main()
