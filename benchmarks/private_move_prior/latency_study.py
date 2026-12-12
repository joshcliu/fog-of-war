"""CPU latency qualification; a busy host is not permission to relax the gate."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.private_move_prior.inventory import read, sha


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--phase', choices=['measure', 'review']); parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['purpose'] == 'private-move-prior-cpu-latency'
    assert sys.platform == 'linux'
    from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
    if args.phase:
        freeze = subprocess.check_output([ROOT / '.tools/bin/uv', 'pip', 'freeze', '--python', sys.executable], text=True)
        assert freeze == (ROOT / plan['runtime']['freezeFile']).read_text()
        (args.output / 'environment.txt').write_text(freeze)
        from benchmarks.private_move_prior.latency import contracts, run, review
        if args.phase == 'measure':
            save(args.output / 'contracts.json', contracts())
            run(ROOT, plan, args.output)
        else:
            save(args.output / 'result.json', review(plan, ROOT / plan['output'] / 'measure'))
        return
    from benchmarks.compute_slot import compute_slot
    from benchmarks.host_admission import HostAdmission, assess
    with compute_slot(plan['id']) as fd:
        out = ROOT / plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out / 'protocol.json', plan)
        def verify():
            observed = {name: sha(ROOT / name) for name in plan['hashes']}
            assert observed == plan['hashes'], 'Pinned latency input changed'
            return observed
        save(out / 'verified-inputs-before.json', verify())
        save(out / 'hardware.json', hardware_gate())
        gate = read(ROOT / plan['predictionReview'] / 'gate.json')
        assert gate['passed'] and gate['predictionPassed']
        admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out / 'admission')
        try:
            save(out / 'progress.json', dict(status='waiting for admitted host', active=None))
            admission.wait('before-timing')
            before = admission.sample()
            env = ['env', 'OMP_NUM_THREADS=1', 'MKL_NUM_THREADS=1', 'OPENBLAS_NUM_THREADS=1', 'CUDA_VISIBLE_DEVICES=']
            for phase in ('measure', 'review'):
                save(out / 'progress.json', dict(status='running', active=phase))
                execution = run_logged([*env, ROOT / plan['runtime']['python'], __file__,
                    '--plan', args.plan.resolve(), '--phase', phase, '--output', out / phase],
                    out / phase, 0, timeout=plan['phaseSeconds'][phase], slot_fd=fd)
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6*1024**3
                if phase == 'measure':
                    after = admission.sample()
                    check = assess(before, after, admission.cpus, os.cpu_count(), plan['hostAdmission'])
                    save(out / 'host-after.json', dict(before=before, after=after, **check))
                    assert check['eligible'], 'Host pressure changed during timing; preserve evidence'
            result = read(out / 'review/result.json')
            save(out / 'verified-inputs-after.json', verify())
            save(out / 'gate.json', dict(completed=True, cpuLatencyPassed=result['passed'],
                predictionPassed=True, offlineValidityPassed=result['passed'],
                observationTransferPassed=None, automaticGames=False, modelIntegrated=False,
                protocolSha256=sha(args.plan), review=result, strengthEvidence=False, defaultChanged=False))
            save(out / 'progress.json', dict(status='completed', cpuLatencyPassed=result['passed'],
                checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as error:
            save(out / 'progress.json', dict(status='failed', error=repr(error),
                checkedAt=datetime.now(timezone.utc).isoformat()))
            raise


if __name__ == '__main__':
    main()
