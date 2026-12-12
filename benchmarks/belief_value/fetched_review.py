"""Passive review of terminal, fetched model evidence. Never fits or infers."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.belief_value.model_review import data_review, prediction_review


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    plan = read(args.plan); out = ROOT / plan['output']
    terminal = read(out / 'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    assert terminal['modelTrained'] and not terminal['strengthEvidence']
    manifest = read(out / 'manifest.json')
    assert manifest['protocolSha256'] == sha(args.plan)
    before = read(out / 'inputs-before.json'); after = read(out / 'inputs-after.json')
    assert before == after == manifest['hashes']
    local = dict(plan['hashes']); local.update(read(ROOT / plan['inventory'])['files'])
    assert all(sha(ROOT / name) == value for name, value in local.items())
    assert all(before[name] == value for name, value in local.items())
    assert all(before[name] == value for name, value in plan['remoteHashes'].items())
    hardware = read(out / 'hardware.json')
    lanes = hardware['lanes']
    assert len(lanes) <= plan['resources']['maximumWorkers']
    assert len({cpu for lane in lanes for cpu in lane}) == sum(map(len, lanes))
    assert all(len(lane) == plan['resources']['logicalCpusPerLane'] for lane in lanes)
    runs = read(out / 'training-executions.json')
    assert len(runs) == 8 and all(r['ok'] and r['returncode'] == 0 for r in runs)
    gpu_ids = set()
    for run in runs:
        assert run['stopReason'] is None and run['cpus'] in lanes
        assert run['peakRssBytes'] <= plan['resources']['workerRssGiB'] * 1024**3
        if run['gpuUuid']:
            gpu_ids.add(run['gpuUuid'])
    assert len(gpu_ids) <= plan['resources']['maximumGpus']
    summary = []
    for arm in ('calibration', 'history', 'marginal', 'joint'):
        for seed in plan['seeds']:
            fit = read(out / f'{arm}-{seed}' / 'result.json')
            execution = read(out / f'{arm}-{seed}' / 'execution.json')
            assert execution in runs and fit['passed']
            assert fit['arm'] == arm and fit['seed'] == seed and fit['testPredictions'] == 0
            assert fit['environment']['cpus'] == sorted(execution['cpus'])
            assert fit['gpuPeakBytes'] <= plan['resources']['gpuMemoryGiB'] * 1024**3
            summary.append(dict(arm=arm, seed=seed, parameters=fit['parameters'],
                                seconds=fit['seconds'], selectedEpoch=fit['selected']['epoch'],
                                gpuPeakBytes=fit['gpuPeakBytes'], rssBytes=fit['maximumRssBytes']))
    evaluation = read(out / 'evaluation-worker/execution.json')
    assert evaluation['ok'] and evaluation['device'] == 'cpu' and evaluation['gpuUuid'] is None
    data = data_review(plan, out); prediction = prediction_review(plan, out)
    assert data == read(out / 'data-review.json')
    assert prediction == read(out / 'prediction-review.json')
    result = dict(passed=True, study=plan['id'], localPins=len(local), remotePins=len(before),
                  data=data, predictions=prediction, fits=summary,
                  parallelLanes=len(lanes), gpuCount=len(gpu_ids), terminal=terminal,
                  reviewerSha256=sha(Path(__file__)),
                  predictionReviewerSha256=sha(ROOT / 'benchmarks/belief_value/model_review.py'),
                  strengthEvidence=False, defaultChanged=False)
    save(args.output, result)
    print(result)


if __name__ == '__main__':
    main()
