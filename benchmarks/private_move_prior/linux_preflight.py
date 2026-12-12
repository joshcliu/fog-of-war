"""Bounded Linux runtime/contracts/synthetic-fit qualification; no historical fit."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def phase(plan, name, folder):
    from benchmarks.sketch5_parallel import save
    runtime = plan['runtime']; freeze = ROOT / runtime['freezeFile']
    assert sha(freeze) == runtime['freezeSha256']
    observed = subprocess.check_output([ROOT / '.tools/bin/uv', 'pip', 'freeze',
        '--python', sys.executable], text=True)
    assert observed == freeze.read_text(), 'Frozen Linux runtime changed'
    (folder / 'environment.txt').write_text(observed)
    import torch, numpy, chess
    torch.set_num_threads(1)
    save(folder / 'runtime.json', dict(python=sys.version, executable=sys.executable,
        torch=torch.__version__, numpy=numpy.__version__, chess=chess.__version__,
        threads=torch.get_num_threads(), cudaVisible=os.environ.get('CUDA_VISIBLE_DEVICES'),
        syntheticOnly=True))
    if name == 'contracts':
        from benchmarks.private_move_prior.contracts import run
        from benchmarks.private_move_prior.fit_contracts import run as fitting_contracts
        private = run(ROOT / plan['output'] / 'native-policy')
        fitting = fitting_contracts()
        return dict(passed=bool(private['passed'] and fitting['passed']),
            privateContracts=private, fittingContracts=fitting, historicalFitting=False)
    if name == 'synthetic-fit':
        from benchmarks.private_move_prior.training_smoke import run
        return run(folder, time.monotonic() + plan['phaseSeconds'][name] - 10)
    raise ValueError('Unknown Linux qualification phase')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--phase', choices=['contracts', 'synthetic-fit']); p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['purpose'] == 'linux-synthetic-qualification'
    assert sys.platform == 'linux'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
    if args.phase:
        try:
            save(args.output / 'result.json', phase(plan, args.phase, args.output))
        except BaseException as error:
            save(args.output / 'failure.json', dict(passed=False, error=repr(error)))
            raise
        return
    with compute_slot(plan['id']) as fd:
        out = ROOT / plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out / 'protocol.json', plan)
        def verify():
            observed = {name: sha(ROOT / name) for name in plan['hashes']}
            assert observed == plan['hashes'], 'Pinned input changed'
            return observed
        save(out / 'verified-inputs-before.json', verify())
        save(out / 'hardware.json', hardware_gate())
        save(out / 'compiler.json', dict(command='g++', version=subprocess.check_output(
            ['g++', '--version'], text=True)))
        save(out / 'progress.json', dict(status='running', phase='build'))
        env = ['env', 'OMP_NUM_THREADS=1', 'MKL_NUM_THREADS=1', 'OPENBLAS_NUM_THREADS=1',
               'CUDA_VISIBLE_DEVICES=', 'PYTHONPATH=' + os.pathsep.join([str(ROOT), str(ROOT / 'vendor/mit-starter')])]
        try:
            execution = run_logged(['g++', '-O2', '-std=c++17', ROOT / 'benchmarks/misty_observation_prior/policy.cpp',
                '-o', out / 'native-policy'], out / 'build', 0, timeout=plan['phaseSeconds']['build'], slot_fd=fd)
            assert execution['returncode'] == 0
            results = {}
            for name in ('contracts', 'synthetic-fit'):
                verify(); save(out / 'progress.json', dict(status='running', phase=name))
                execution = run_logged([*env, ROOT / plan['runtime']['python'], __file__, '--plan', args.plan.resolve(),
                    '--phase', name, '--output', out / name], out / name, 0,
                    timeout=plan['phaseSeconds'][name], slot_fd=fd)
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6 * 1024**3
                results[name] = read(out / name / 'result.json'); assert results[name]['passed']
            save(out / 'verified-inputs-after.json', verify())
            save(out / 'gate.json', dict(passed=True, phases=results,
                protocolSha256=sha(args.plan), nativePolicySha256=sha(out / 'native-policy'),
                syntheticOnly=True, historicalFitting=False, authenticDataQualified=False,
                latencyQualified=False, strengthEvidence=False, automaticTraining=False,
                automaticGames=False, defaultChanged=False))
            save(out / 'progress.json', dict(status='completed', passed=True,
                checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as error:
            save(out / 'progress.json', dict(status='failed', error=repr(error), historicalFitting=False,
                checkedAt=datetime.now(timezone.utc).isoformat()))
            raise


if __name__ == '__main__':
    main()
