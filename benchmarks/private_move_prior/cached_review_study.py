"""Independent saved-prediction audit plus corruption checks; no model execution."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--child', action='store_true'); p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and plan['purpose'] == 'cached-independent-prediction-review'
    from benchmarks.private_move_prior.inventory import sha, read
    from benchmarks.sketch5_parallel import save, run_logged
    base = ROOT / plan['syntheticStudy'] / 'synthetic-fit'
    if args.child:
        freeze = subprocess.check_output([ROOT / '.tools/bin/uv', 'pip', 'freeze',
            '--python', sys.executable], text=True)
        assert freeze == (ROOT / plan['runtime']['freezeFile']).read_text()
        (args.output / 'environment.txt').write_text(freeze)
        import numpy as np
        from benchmarks.private_move_prior.prediction_review_v2 import review
        original = review(base / 'synthetic-data', base / 'fitting', base / 'evaluation')
        assert original['passed'] and original['syntheticOnly']
        save(args.output / 'independent-review.json', original)
        failures = []
        for case in ('wrong-label', 'changed-probabilities', 'false-metric', 'missing-seed', 'false-gate'):
            with tempfile.TemporaryDirectory(prefix='prediction-corruption-') as tmp:
                evaluation = Path(tmp) / 'evaluation'
                shutil.copytree(base / 'evaluation', evaluation)
                report = read(evaluation / 'result.json'); seed = report['seeds'][0]['seed']
                if case in ('wrong-label', 'changed-probabilities'):
                    path = evaluation / f'{seed}-predictions.npz'
                    with np.load(path, allow_pickle=False) as z:
                        arrays = {k: z[k].copy() for k in z.files}
                    if case == 'wrong-label':
                        arrays['labels'][0] = 1 - arrays['labels'][0]
                    else:
                        arrays['probabilities'][:2] = arrays['probabilities'][:2][::-1]
                    np.savez_compressed(path, **arrays)
                    report['seeds'][0]['predictionsSha256'] = sha(path)
                elif case == 'false-metric':
                    path = evaluation / f'{seed}-records.json'; records = read(path)
                    records['candidate'][0]['loss'] += .2
                    save(path, records); report['seeds'][0]['recordsSha256'] = sha(path)
                elif case == 'missing-seed':
                    selection = read(evaluation / 'selection.json'); selection.pop()
                    save(evaluation / 'selection.json', selection)
                else:
                    report['predictionPassed'] = not report['predictionPassed']
                save(evaluation / 'result.json', report)
                try:
                    review(base / 'synthetic-data', base / 'fitting', evaluation)
                except (AssertionError, ValueError, IndexError, KeyError):
                    failures.append(case)
                else:
                    raise AssertionError('Corrupted prediction evidence accepted: ' + case)
        actual = ROOT / plan['historicalStudy']
        historical = review(actual / 'data', actual / 'fit', actual / 'evaluate/predictions')
        assert historical['passed'] and not historical['syntheticOnly']
        save(args.output / 'historical-review.json', historical)
        save(args.output / 'result.json', dict(passed=True, rejected=failures,
            syntheticOnly=False, modelCalls=0, historicalFitting=False, strengthEvidence=False,
            predictionPassed=historical['predictionPassed'], historicalReviewSha256=sha(args.output / 'historical-review.json')))
        return
    from benchmarks.compute_slot import compute_slot
    with compute_slot(plan['id']) as fd:
        out = ROOT / plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out / 'protocol.json', plan)
        def verify():
            observed = {name: sha(ROOT / name) for name in plan['hashes']}
            assert observed == plan['hashes']
            return observed
        save(out / 'verified-inputs-before.json', verify())
        assert read(ROOT / plan['syntheticStudy'] / 'gate.json')['passed']
        original = ROOT / plan['historicalStudy']
        assert read(original / 'fit/result.json')['passed']
        assert read(original / 'progress.json')['status'] == 'failed'
        failed = read(original / 'prediction-review/execution.json')
        assert 'wall-clock limit' in failed['error']
        assert read(original / 'evaluate/execution.json')['returncode'] == 0
        result = run_logged(['env', 'OPENBLAS_NUM_THREADS=1', 'OMP_NUM_THREADS=1', 'MKL_NUM_THREADS=1',
            'CUDA_VISIBLE_DEVICES=', ROOT / plan['runtime']['python'], __file__, '--plan', args.plan.resolve(),
            '--child', '--output', out / 'review'], out / 'review', 0, timeout=plan['wallSeconds'], slot_fd=fd)
        assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6 * 1024**3
        audit = read(out / 'review/result.json'); assert audit['passed'] and len(audit['rejected']) == 5
        save(out / 'verified-inputs-after.json', verify())
        save(out / 'gate.json', dict(audit, protocolSha256=sha(args.plan),
            authenticDataQualified=True, latencyQualified=False, offlineValidityPassed=False, automaticTraining=False,
            automaticGames=False, defaultChanged=False))


if __name__ == '__main__':
    main()
