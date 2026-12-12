"""Two frozen recurrent fits, then one held-out CPU evaluation per seed.

No game or release mutation is dispatched by this runner. A data or fit failure
is preserved; this entry point cannot resume or overwrite an existing study.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import sha


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def pins(plan):
    actual = {p: sha(ROOT / p) for p in plan['hashes']}
    assert actual == plan['hashes'], 'Frozen source or collection evidence changed'
    return actual


def execute(command, environment, folder, seconds):
    folder.mkdir(exist_ok=False)
    write(folder / 'command.json', command)
    began = time.monotonic()
    with (folder / 'run.log').open('x') as log:
        child = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
        timeout = False
        try:
            code = child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            timeout = True
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            code = child.returncode
    result = dict(returncode=code, timedOut=timeout, passed=code == 0 and not timeout,
                  seconds=time.monotonic() - began)
    write(folder / 'execution.json', result)
    return result


def run(path):
    plan = read(path)
    assert plan['status'] == 'registered' and plan['kind'] == 'private-teacher-fit'
    assert len(set(plan['trainingSeeds'])) == 2 and len(set(plan['gpus'])) == 2
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    with compute_slot(plan['id']):
        before = pins(plan)
        write(out / 'inputs-before.json', before)
        write(out / 'protocol.json', plan)
        review = read(ROOT / plan['collectionReview'])
        assert review['passed'] and not review['qualificationOnly'] and review['collectionGames'] == 512
        assert read(ROOT / plan['collection'] / 'collection.json')['dataGate']
        allowed = os.sched_getaffinity(0)
        lanes = plan['cpuLanes']
        assert len(lanes) == 2 and all(len(x) == 4 and set(x) <= allowed for x in lanes)
        assert not set(lanes[0]) & set(lanes[1])
        gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=index,name,memory.total,memory.free,utilization.gpu',
                                       '--format=csv,noheader,nounits'], text=True)
        write(out / 'resources-before.json', dict(gpus=gpu, cpuLanes=lanes, load=os.getloadavg()))
        observed = {int(row.split(',')[0]): row.split(',') for row in gpu.splitlines()}
        for index in plan['gpus']:
            assert float(observed[index][3]) >= 28 * 1024, 'Insufficient GPU memory for registered fit'
        base = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                    CUBLAS_WORKSPACE_CONFIG=':4096:8', PYTHONPATH=str(ROOT))
        def fit(i):
            seed = plan['trainingSeeds'][i]
            environment = dict(base, CUDA_VISIBLE_DEVICES=str(plan['gpus'][i]))
            command = ['taskset', '-c', ','.join(map(str, lanes[i])), str(ROOT / plan['python']), '-B', '-u',
                       'benchmarks/private_teacher/fit.py', '--plan', str(path), '--seed', str(seed),
                       '--output', str(out / f'fit-{seed}')]
            return execute(command, environment, out / f'fit-execution-{seed}', plan['fitWallSeconds'])
        with ThreadPoolExecutor(max_workers=2) as pool:
            executions = list(pool.map(fit, range(2)))
        write(out / 'fit-executions.json', executions)
        assert all(r['passed'] for r in executions), 'At least one fit failed; no holdout access'
        fits = [read(out / f'fit-{seed}/result.json') for seed in plan['trainingSeeds']]
        models = [r['selected'] | dict(seed=r['seed']) for r in fits]
        # This selection is immutable and exists before either test split opens.
        winner = min(models, key=lambda r: (r['validation']['nll'], r['seed']))
        write(out / 'selection.json', dict(models=models, validationWinner=winner,
                                           rule='lowest validation NLL, then smaller training seed'))
        evaluations = []
        for i, model in enumerate(models):
            seed = model['seed']
            command = ['taskset', '-c', ','.join(map(str, lanes[i])), str(ROOT / plan['python']), '-B', '-u',
                       'benchmarks/private_teacher/heldout.py', '--plan', str(path),
                       '--checkpoint', str(ROOT / model['checkpoint']), '--output', str(out / f'test-{seed}')]
            execution = execute(command, dict(base, CUDA_VISIBLE_DEVICES=''), out / f'test-execution-{seed}',
                                plan['evaluationWallSeconds'])
            assert execution['passed'], 'Held-out CPU replay failed; no rerun'
            evaluations.append(read(out / f'test-{seed}/result.json'))
        after = pins(plan)
        write(out / 'inputs-after.json', after)
        assert before == after
        gate = dict(passed=all(r['passed'] for r in evaluations), perSeed=[r['checks'] for r in evaluations],
                    strengthEvidence=False, gamesLaunched=0, selectedCheckpoint=winner['checkpoint'])
        write(out / 'offline-gate.json', gate)
        write(out / 'terminal.json', dict(failed=False, provenancePassed=True, offlineGate=gate['passed']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    # The source-owning supervisor records errors and cleans up descendants.
    # Do not write into an existing output even if a duplicate invocation fails.
    run(args.plan.resolve())
