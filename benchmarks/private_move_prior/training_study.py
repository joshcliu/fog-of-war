"""One preregistered, two-seed historical fit; never launches playing bots.

The qualified private-data export is rebuilt and audited on Linux. Both seeds
finish before held-out prediction; saved predictions receive a separate reader.
Synthetic smoke checkpoints cannot be used as initial weights.
"""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.private_move_prior.inventory import read, sha


def phase(plan, name, folder):
    from benchmarks.sketch5_parallel import save
    freeze = subprocess.check_output([ROOT / '.tools/bin/uv', 'pip', 'freeze',
        '--python', sys.executable], text=True)
    assert freeze == (ROOT / plan['runtime']['freezeFile']).read_text()
    (folder / 'environment.txt').write_text(freeze)
    qualified = ROOT / plan['qualifiedData']; root = ROOT / plan['output']
    if name == 'build':
        qualified.mkdir(exist_ok=False)
        for source, binary in [('benchmarks/private_move_prior/private_policy.cpp', 'native-policy'),
                               ('benchmarks/misty_observation_prior/policy.cpp', 'native-policy-fullstate-audit')]:
            command = ['g++', '-O2', '-std=c++17', str(ROOT / source), '-o', str(qualified / binary)]
            subprocess.run(command, check=True, timeout=100)
            save(folder / (binary + '.json'), dict(command=command, sourceSha256=sha(ROOT / source),
                binarySha256=sha(qualified / binary)))
        return dict(passed=True, compiler=subprocess.check_output(['g++', '--version'], text=True))
    if name == 'export':
        from benchmarks.private_move_prior.contracts_v2 import run
        from benchmarks.private_move_prior.prepare_v2 import export_game
        private = run(qualified / 'native-policy', qualified / 'native-policy-fullstate-audit')
        assert private['passed'] and private['contracts'] == 16
        save(qualified / 'contracts.json', private)
        inventory = read(ROOT / plan['inventory']); records = []
        export = qualified / 'export'; export.mkdir(exist_ok=False)
        for i, spec in enumerate(inventory['games']):
            name = f'game-{i:04d}'; row = export_game(spec, qualified / 'native-policy', export / name)
            records.append(dict(id=spec['id'], group=spec['group'], split=spec['split'], family=spec['family'],
                directory=name, recordSha256=sha(export / name / 'record.json'),
                decisions=sum(r['decisions'] for r in row['roles']), captures=sum(r['captures'] for r in row['roles'])))
            save(folder / 'progress.json', dict(completedGames=len(records), expectedGames=184))
        assert len(records) == 184 and sum(r['decisions'] for r in records) == 17238
        save(export / 'dataset.json', dict(inventorySha256=sha(ROOT / plan['inventory']),
            records=records, modelFitted=False, strengthEvidence=False))
        return dict(passed=True, games=len(records), decisions=17238, modelUpdates=0)
    if name == 'data-review':
        from benchmarks.private_move_prior.review import review
        result = review(dict(output=plan['qualifiedData'], inventory=plan['inventory']))
        assert result['passed'] and result['completeGames'] == 184 and result['decisions'] == 17238
        save(qualified / 'gate.json', dict(passed=True, contracts=read(qualified / 'contracts.json'),
            independentReview=result, datasetSha256=result['datasetSha256'], modelFitted=False,
            syntheticOnly=False, strengthEvidence=False))
        return result
    if name == 'fit':
        from benchmarks.private_move_prior.fit import fit_seed, SEEDS, SETTINGS
        assert list(SEEDS) == plan['seeds'] and SETTINGS == plan['settings']
        deadline = time.monotonic() + plan['phaseSeconds']['fit'] - 20
        receipts = [fit_seed(qualified, folder / str(seed), seed, deadline) for seed in SEEDS]
        return dict(passed=True, seeds=[dict(seed=r['seed'], selected=r['selected'],
            elapsedSeconds=r['elapsedSeconds']) for r in receipts],
            historicalFitting=True, heldOutPredictions=0, strengthEvidence=False)
    if name == 'evaluate':
        from benchmarks.private_move_prior.evaluate import evaluate
        return evaluate(qualified, root / 'fit', folder / 'predictions')
    if name == 'prediction-review':
        from benchmarks.private_move_prior.prediction_review import review
        result = review(qualified, root / 'fit', root / 'evaluate/predictions')
        assert result['passed'] and not result['syntheticOnly']
        return result
    raise ValueError('Unknown historical fit phase')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--phase', choices=['build', 'export', 'data-review', 'fit', 'evaluate', 'prediction-review'])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    assert sys.platform == 'linux' and plan['status'] == 'registered'
    assert plan['purpose'] == 'historical-private-move-prior-fit'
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
            assert observed == plan['hashes'], 'Historical fit inputs changed'
            return observed
        save(out / 'verified-inputs-before.json', verify())
        save(out / 'hardware.json', hardware_gate())
        for name in plan['requiredGates']:
            assert read(ROOT / name)['passed'], 'Required qualification failed: ' + name
        env = ['env', 'OMP_NUM_THREADS=1', 'MKL_NUM_THREADS=1', 'OPENBLAS_NUM_THREADS=1',
            'CUDA_VISIBLE_DEVICES=', 'PYTHONPATH=' + os.pathsep.join([str(ROOT), str(ROOT / 'vendor/mit-starter')])]
        results = {}; started = time.monotonic()
        try:
            for name in ('build', 'export', 'data-review', 'fit', 'evaluate', 'prediction-review'):
                verify()
                save(out / 'progress.json', dict(status='running', phase=name,
                    checkedAt=datetime.now(timezone.utc).isoformat()))
                execution = run_logged([*env, ROOT / plan['runtime']['python'], __file__,
                    '--plan', args.plan.resolve(), '--phase', name, '--output', out / name],
                    out / name, 0, timeout=plan['phaseSeconds'][name], slot_fd=fd)
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6 * 1024**3
                results[name] = read(out / name / 'result.json')
                if name != 'evaluate':
                    assert results[name]['passed']
            save(out / 'verified-inputs-after.json', verify())
            prediction = results['evaluate']['predictionPassed']
            # A clean negative predictive result completes the study. It cannot
            # be promoted to an offline validity pass without a latency study.
            save(out / 'gate.json', dict(completed=True, predictionPassed=prediction,
                independentReviewPassed=True, cpuLatencyPassed=None, offlineValidityPassed=False,
                protocolSha256=sha(args.plan), datasetSha256=results['data-review']['datasetSha256'],
                seeds=results['fit']['seeds'], activeSeconds=time.monotonic()-started,
                historicalFitting=True, strengthEvidence=False, automaticGames=False,
                defaultChanged=False, next='Separate pinned latency and untouched-history observation test only if prediction passes.'))
            save(out / 'progress.json', dict(status='completed', predictionPassed=prediction,
                independentReviewPassed=True, checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as error:
            save(out / 'progress.json', dict(status='failed', error=repr(error),
                checkedAt=datetime.now(timezone.utc).isoformat()))
            raise


if __name__ == '__main__':
    main()
