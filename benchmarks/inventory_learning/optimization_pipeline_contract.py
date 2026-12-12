"""Qualify fixed snapshots on old training fixtures, without real model selection."""
import argparse
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.spatial_pipeline_contract import mechanics
from benchmarks.inventory_learning.optimization_snapshots import ARMS, key, seal, snapshot_plan, validate
from benchmarks.inventory_learning.spatial_data import read, save, sha


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); validate(plan)
    output = ROOT / plan['output']; output.mkdir(exist_ok=False); start = time.monotonic()
    def timeout(*_): raise TimeoutError('Fixed-budget pipeline wall limit')
    signal.signal(signal.SIGALRM, timeout); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']) as fd:
            for name, digest in plan['hashes'].items(): assert sha(ROOT / name) == digest, name
            save(output / 'protocol.json', plan)
            save(output / 'mechanics.json', mechanics(plan))
            executions = []
            def run(script, folder, *args, protocol=a.plan.resolve()):
                folder.mkdir(exist_ok=False)
                cmd = [sys.executable, '-B', str(ROOT / script), *args,
                       '--plan', str(protocol), '--output', str(folder)]
                with (folder / 'stdout.txt').open('x') as out, (folder / 'stderr.txt').open('x') as err:
                    result = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=err,
                                            pass_fds=(fd,), timeout=120)
                record = dict(command=cmd, returncode=result.returncode)
                save(folder / 'execution.json', record); executions.append(record)
                assert result.returncode == 0, folder
            for seed in plan['fit']['seeds']:
                for arm in ARMS:
                    run('benchmarks/inventory_learning/spatial_fit.py', output / f'{arm}-{seed}',
                        '--arm', arm, '--seed', str(seed))
            sealed = seal(plan)
            # Independent short fits must exactly match the same prefix of a
            # longer fit: initial weights, data order and optimizer trajectory.
            short = plan['snapshotEpochs'][0]
            short_plan = dict(plan, fit=dict(plan['fit'], epochs=short))
            short_path = output / 'independent-short-plan.json'; save(short_path, short_plan)
            prefix_parity = []
            for seed in plan['fit']['seeds']:
                for arm in ARMS:
                    dest = output / f'independent-short-{arm}-{seed}'
                    run('benchmarks/inventory_learning/spatial_fit.py', dest,
                        '--arm', arm, '--seed', str(seed), protocol=short_path)
                    fit = read(dest / 'result.json')
                    original = read(output / f'{arm}-{seed}' / 'result.json')
                    for epoch in range(1, short + 1):
                        left = torch.load(ROOT / fit['epochs'][epoch-1]['checkpoint'], weights_only=True)
                        right = torch.load(ROOT / original['epochs'][epoch-1]['checkpoint'], weights_only=True)
                        assert left.keys() == right.keys()
                        assert all(left[k] == right[k] for k in left if k != 'state')
                        assert left['state'].keys() == right['state'].keys()
                        assert all(torch.equal(left['state'][k], right['state'][k]) for k in left['state'])
                    prefix_parity.append(dict(arm=arm, seed=seed, epochs=short, exact=True))
            rejected = 0
            for bad in ([plan['snapshotEpochs'][1], plan['snapshotEpochs'][0]],
                        [plan['snapshotEpochs'][0], plan['fit']['epochs'] + 1]):
                try: validate(dict(plan, snapshotEpochs=bad))
                except AssertionError: rejected += 1
                else: raise AssertionError('Invalid snapshot declaration accepted')
            try: snapshot_plan(plan, plan['fit']['epochs'] + 1)
            except AssertionError: rejected += 1
            else: raise AssertionError('Unregistered epoch accepted')
            for seed in plan['fit']['seeds']:
                for arm in ARMS:
                    for epoch in plan['snapshotEpochs']:
                        run('benchmarks/inventory_learning/optimization_snapshots.py',
                            output / ('evaluate-' + key(arm, seed, epoch)), 'evaluate',
                            '--arm', arm, '--seed', str(seed), '--epoch', str(epoch))
            run('benchmarks/inventory_learning/optimization_snapshots.py', output / 'review', 'review')
            reviewed = read(output / 'review/result.json'); assert reviewed['integrityPassed']
            assert set(sealed) == set(reviewed['models'])
            for name, digest in plan['hashes'].items(): assert sha(ROOT / name) == digest, name
            save(output / 'result.json', dict(passed=True, executions=executions,
                exactShortFitPrefixParity=prefix_parity, invalidSnapshotDeclarationsRejected=rejected,
                frozenEpochSelection=True, independentReviewPassed=True, originalTrainingFixturesOnly=True,
                toyDevelopmentGateIgnored=True, predictionClaim=False, strengthClaim=False,
                seconds=time.monotonic()-start))
            print('Fixed-budget snapshot pipeline and independent short-fit parity passed.', flush=True)
    except BaseException as error:
        save(output / 'failure.json', dict(error=repr(error), traceback=traceback.format_exc())); raise
    finally: signal.alarm(0)


if __name__ == '__main__': main()
