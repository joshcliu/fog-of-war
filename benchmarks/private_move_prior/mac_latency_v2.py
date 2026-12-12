"""Separate Mac portability and latency qualification of unchanged Linux weights."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.private_move_prior.inventory import read, sha
from benchmarks.misty_reachability.local import locked_job, save


def portability(plan, output):
    import numpy as np
    import torch
    from research.move_prior.model import MovePrior
    from benchmarks.private_move_prior.latency import validate
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    qualified = ROOT/plan['qualifiedData']; manifest = read(qualified/'export/dataset.json')
    rows = []; opened = []; needed = plan['portability']['decisions']; skip = plan['portability']['offset']; total = needed + skip
    for game in manifest['records']:
        if game['split'] not in ('test-group', 'test-family'):
            continue
        folder = qualified/'export'/game['directory']; record = read(folder/'record.json')
        assert sha(folder/'record.json') == game['recordSha256']
        for role in record['roles']:
            path = folder/role['file']; assert sha(path) == role['sha256']
            opened.append(str(path.relative_to(ROOT)))
            with np.load(path, allow_pickle=False) as data:
                features, actions, masks = data['features'], data['actions'], data['mask']
            for f, a, m in zip(features, actions, masks, strict=True):
                count = int(m.sum()); assert m[:count].all() and not m[count:].any()
                rows.append((f, a[:count]))
                if len(rows) == total:
                    break
            if len(rows) == total:
                break
        if len(rows) == total:
            break
    assert len(rows) == total and needed == 128
    rows = rows[skip:]
    maximum = max(len(a) for _, a in rows)
    features = np.stack([f for f, _ in rows]).astype(np.float32); actions = np.zeros((needed, maximum, 3), dtype=np.int64)
    masks = np.zeros((needed, maximum), dtype=np.bool_)
    for i, (_, a) in enumerate(rows):
        actions[i, :len(a)] = a; masks[i, :len(a)] = True
    reports = []
    with torch.inference_mode():
        for spec in plan['models']:
            checkpoint = torch.load(ROOT/spec['checkpoint'], map_location='cpu', weights_only=True)
            assert sha(ROOT/spec['checkpoint']) == spec['sha256']
            assert checkpoint['seed'] == spec['seed'] and checkpoint['epoch'] == spec['epoch']
            model = MovePrior().cpu().eval(); model.load_state_dict(checkpoint['state'], strict=True)
            observed = model(torch.from_numpy(features), torch.from_numpy(actions), torch.from_numpy(masks)).numpy()
            validate(observed, masks)
            path = ROOT/plan['portability']['linuxPredictions']/f"{spec['seed']}-predictions.npz"
            with np.load(path, allow_pickle=False) as data:
                offsets, expected, old_actions = data['offsets'], data['probabilities'], data['actions']
            differences = []
            for i, (_, a) in enumerate(rows):
                start, end = offsets[i+skip:i+skip+2]
                assert end-start == len(a) and np.array_equal(old_actions[start:end], a)
                differences.extend(np.abs(observed[i, :len(a)]-expected[start:end]).tolist())
            np.savez_compressed(output/f"{spec['seed']}.npz", probabilities=observed, mask=masks)
            error = max(differences)
            reports.append(dict(seed=spec['seed'], maximumAbsoluteDifference=error,
                passed=error <= plan['portability']['absoluteTolerance'], referenceSha256=sha(path)))
    return dict(passed=all(r['passed'] for r in reports), seeds=reports, decisionsPerSeed=needed,
        openedFiles=opened, fitting=False, outcomeLabelsOpened=False, accuracyReevaluated=False,
        selection='Decisions128through255ofpreviously evaluated data, fixed before execution; portability only.')


def host(plan):
    load = list(os.getloadavg()); cpus = os.cpu_count()
    return dict(loadAverage=load, logicalCpus=cpus,
                eligible=load[0]/cpus <= plan['hostAdmission']['maximumLoadPerLogicalCPU'])


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--phase', choices=['portability', 'measure', 'review'])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and plan['purpose'] == 'mac-private-prior-portability-latency'
    assert sys.platform == 'darwin'
    if args.phase:
        from benchmarks.private_move_prior.qualify import identity
        identity(plan, args.output)
        if args.phase == 'portability':
            result = portability(plan, args.output)
        else:
            from benchmarks.private_move_prior.latency import contracts, run, review
            if args.phase == 'measure':
                save(args.output/'contracts.json', contracts())
                run(ROOT, plan, args.output)
                return
            result = review(plan, ROOT/plan['output']/'measure')
        save(args.output/'result.json', result)
        return
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT/'vendor/mit-starter')]),
                       OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
        gate = read(ROOT/plan['predictionReview']/'gate.json')
        assert gate['passed'] and gate['predictionPassed']
        for phase in ('portability', 'measure', 'review'):
            before = host(plan); save(job.out/(phase+'-host-before.json'), before)
            assert before['eligible'], 'Mac load above registered limit; no retry'
            folder = job.run(phase, [sys.executable, __file__, '--plan', args.plan.resolve(),
                                   '--phase', phase, '--output', job.out/phase], plan['phaseSeconds'][phase])
            after = host(plan); save(job.out/(phase+'-host-after.json'), after)
            assert after['eligible'], 'Mac load changed; preserve timing without qualification'
            if phase == 'portability':
                assert read(folder/'result.json')['passed'], 'Frozen Linux predictions differ on Mac'
        result = read(job.out/'review/result.json')
        save(job.out/'gate.json', dict(passed=result['passed'], cpuLatencyPassed=result['passed'],
            portabilityPassed=True, review=result, protocolSha256=sha(args.plan),
            host='macOS', linuxLatencyPassed=False, observationTransferPassed=False,
            modelIntegrated=False, automaticGames=False, defaultChanged=False, strengthEvidence=False))
        job.record(cpuLatencyPassed=result['passed'], host='macOS', linuxQualified=False)


if __name__ == '__main__':
    main()
