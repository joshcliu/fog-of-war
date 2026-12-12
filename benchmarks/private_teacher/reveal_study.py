"""Run four preregistered fits under one compute owner; select on validation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.fit_study import execute, pins, read, write


def run(path):
    plan = read(path)
    assert plan['status'] == 'registered' and plan['kind'] == 'private-teacher-reveal'
    out = ROOT / plan['output']
    with compute_slot(plan['id']):
        out.mkdir(exist_ok=False)
        before = pins(plan)
        write(out / 'inputs-before.json', before)
        write(out / 'protocol.json', plan)
        assert len(plan['workers']) == 4
        observed = subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.free,utilization.gpu',
                                            '--format=csv,noheader,nounits'], text=True)
        write(out / 'resources-before.json',dict(gpus=observed,load=os.getloadavg(),workers=plan['workers']))
        free = {int(vals[0]): int(vals[2]) for vals in (s.split(',') for s in observed.splitlines())}
        cpus = [c for w in plan['workers'] for c in w['cpus']]
        assert len(set(cpus)) == len(cpus) and set(cpus) <= os.sched_getaffinity(0)
        assert len({w['gpu'] for w in plan['workers']}) == 4 and all(free[w['gpu']] >= 28*1024 for w in plan['workers'])
        def fit(w):
            name = f"{w['arm']}-{w['seed']}"
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(w['gpu']), OMP_NUM_THREADS='1',
                       OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUBLAS_WORKSPACE_CONFIG=':4096:8')
            command = ['taskset','-c',','.join(map(str,w['cpus'])),sys.executable,'-B','-u',
                       'benchmarks/private_teacher/reveal_fit.py','--plan',str(path),'--seed',str(w['seed']),
                       '--arm',w['arm']]
            return execute(command,env,out / ('execution-' + name),plan['fitWallSeconds'])
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(fit,plan['workers']))
        write(out / 'executions.json', outcomes)
        assert all(x['passed'] for x in outcomes), 'A fit failed; preserve all artifacts for review'
        pairs = {}
        for seed in plan['trainingSeeds']:
            pair = {arm: read(out/f'{arm}-{seed}/result.json') for arm in ('control','reveal')}
            for key in ('initialActor','orderDigest','batchesPerEpoch'):
                assert pair['control'][key] == pair['reveal'][key], key
            pairs[seed] = {arm: info['selected'] for arm,info in pair.items()}
        write(out/'selection.json', dict(pairs=pairs,
            validationWinner=min(pairs,key=lambda s:(pairs[s]['reveal']['validation']['nll'],s))))
        by_seed = {}
        for seed,pair in pairs.items():
            control, treatment = [pair[a]['validation'] for a in ('control','reveal')]
            by_seed[seed] = dict(agreement=treatment['postOpeningTop3'] >= plan['minLateTop3'],
                                 likelihood=treatment['nll'] <= plan['maxUniformRatio'] * treatment['uniformNll'],
                                 improvesNll=treatment['nll'] < control['nll'])
        after = pins(plan)
        assert before == after
        write(out/'inputs-after.json', after)
        write(out/'terminal.json',dict(validationGate=all(all(c.values()) for c in by_seed.values()),
              perSeed=by_seed, provenancePassed=True, failed=False, testAccess=False, gamesLaunched=0))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    run(parser.parse_args().plan.resolve())
