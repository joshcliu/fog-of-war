"""One compute owner for audited joint-placement learning and sealed evaluation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.inventory_learning.learning_data import ARMS, read, save, sha

spec = importlib.util.spec_from_file_location('_joint_process_tree', ROOT / 'scripts/learning/process_tree.py')
processes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(processes)
process_tree = processes.process_tree


def devices():
    query = subprocess.run(['nvidia-smi', '--query-gpu=uuid,memory.total,memory.used,utilization.gpu',
                            '--format=csv,noheader,nounits'], text=True, capture_output=True)
    apps = subprocess.run(['nvidia-smi', '--query-compute-apps=gpu_uuid,pid',
                           '--format=csv,noheader,nounits'], text=True, capture_output=True)
    available = []
    if query.returncode == apps.returncode == 0:
        for line in query.stdout.splitlines():
            uuid, total, used, util = [x.strip() for x in line.split(',')]
            if float(total) >= 24*1024 and float(used) <= 512 and float(util) <= 5 and uuid not in apps.stdout:
                available.append(uuid)
    return dict(query=query.stdout, apps=apps.stdout, errors=[query.stderr, apps.stderr], available=available[:4])


def aggregate_data(plan, out, shard_count):
    rows = []
    for i in range(shard_count):
        result = read(out / f'export-{i:02d}' / 'result.json')
        assert result['passed'] and result['shard'] == i
        rows.extend(result['games'])
    inventory = read(ROOT / plan['inventory'])
    expected = {r['id']: r for r in inventory['games'] if r['split'] in ('train', 'validation', 'test')}
    assert len(rows) == len(expected) and {r['id'] for r in rows} == expected.keys()
    usable = []
    excluded = []
    for row in sorted(rows, key=lambda r: r['id']):
        assert row['group'] == expected[row['id']]['group'] and row['split'] == expected[row['id']]['split']
        assert row['sourceSha256'] == expected[row['id']]['sha256']
        post = False
        for stream in row['streams']:
            assert stream['privateRedactionPassed'] and stream['futurePrefixPassed']
            assert stream['typedCaptureRedactionPassed'] and stream['typedCapturePrefixPassed']
            assert stream['independentCaptureLedgerPassed'] and stream['allActualTargetsAdmitted']
            assert sha(ROOT / stream['path']) == stream['sha256']
            with np.load(ROOT / stream['path'], allow_pickle=False) as data:
                for i, t in enumerate(data['decisions']):
                    if t >= 24 and (~data['features'][t, 12]).any():
                        post = True
                        break
        row['postOpeningEligible'] = post
        if row['usable']:
            usable.append(row)
        else:
            excluded.append(dict(**row, exclusionReason='One perspective has no executed decision; retained, no value label'))
    groups = {split: {r['group'] for r in usable if r['split'] == split and r['postOpeningEligible']}
              for split in ('train', 'validation', 'test')}
    assert not (groups['train'] & groups['validation'] or groups['train'] & groups['test'] or groups['validation'] & groups['test'])
    admitted = all(len(groups[split]) >= plan['minimumEvaluationGroups'] for split in ('validation', 'test'))
    result = dict(games=usable, excluded=excluded, postOpeningGroups={k: len(v) for k, v in groups.items()},
                  admitted=admitted, privateExportPassed=True, labelsAfterPrivateExport=True)
    save(out / 'data-index.json', result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT / plan['output']
        out.mkdir(exist_ok=False)
        save(out / 'protocol.json', plan)
        pins = {**plan['hashes'], **plan['remoteHashes']}
        def verify():
            actual = {p: sha(ROOT / p) for p in pins}
            assert actual == pins
            return actual
        save(out / 'inputs-before.json', verify())
        start = time.monotonic()
        failed = True
        admitted = False
        trained = False
        scientific = None
        attempts = []
        progress_lock = threading.Lock()
        hw = hardware(plan['resources'], plan['resources']['maximumWorkers'])
        save(out / 'hardware.json', hw)
        lanes = hw['lanes']
        os.sched_setaffinity(0, {c for lane in lanes for c in lane})
        python = ROOT / plan['python']
        def progress(status, row=None):
            with progress_lock:
                if row is not None:
                    attempts.append(row)
                path = out / 'progress.tmp'
                path.write_text(json.dumps(dict(status=status, checkedAt=datetime.now(timezone.utc).isoformat(),
                                               seconds=time.monotonic()-start, attempts=attempts)))
                path.replace(out / 'progress.json')
        def run(command, folder, lane, timeout, uuid=None):
            folder.mkdir(exist_ok=False)
            begin = time.monotonic()
            peak = 0
            error = None
            cmd = ['taskset', '-c', ','.join(map(str, lanes[lane])), str(python), '-B', '-u', *map(str, command)]
            env = dict(os.environ, PYTHONPATH=str(ROOT), CUDA_VISIBLE_DEVICES=uuid or '', OMP_NUM_THREADS='1',
                       OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUBLAS_WORKSPACE_CONFIG=':4096:8')
            with (folder / 'stdout.txt').open('x') as stdout, (folder / 'stderr.txt').open('x') as stderr:
                child = subprocess.Popen(cmd, cwd=ROOT, stdout=stdout, stderr=stderr, env=env,
                                         pass_fds=(fd,), start_new_session=True)
                try:
                    while child.poll() is None:
                        rss, _ = process_tree(child.pid)
                        peak = max(peak, rss)
                        if peak > plan['resources']['workerRssGiB']*1024**3:
                            raise MemoryError('Worker RSS limit')
                        if time.monotonic()-begin > timeout:
                            raise TimeoutError('Worker elapsed limit')
                        time.sleep(.25)
                except BaseException as exc:
                    error = repr(exc)
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                code = child.wait()
            record = dict(ok=code == 0 and error is None, returncode=code, error=error, command=cmd,
                          pid=child.pid, cpus=lanes[lane], gpuUuid=uuid, peakRssBytes=peak, seconds=time.monotonic()-begin)
            save(folder / 'execution.json', record)
            return record
        try:
            progress('qualifying-environment')
            expected = read(ROOT / plan['environmentReceipt'])
            freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', str(python)], text=True)
            assert freeze == expected['freeze'] and sha(python) == expected['pythonSha256']
            save(out / 'environment.json', dict(python=sys.version, freeze=freeze, pythonSha256=sha(python)))
            r = run(['benchmarks/inventory_learning/device_contracts.py', '--seed', plan['contractSeed'], '--device', 'cpu',
                     '--output', out / 'cpu-contracts.json'], out / 'cpu-contract-worker', 0, 600)
            assert r['ok'] and read(out / 'cpu-contracts.json')['passed']
            progress('exporting-audited-private-streams')
            (out / 'data').mkdir()
            count = len(lanes)
            def export(item, lane):
                i = item['shard']
                r = run(['benchmarks/inventory_learning/export_worker.py', '--plan', args.plan.resolve(), '--shard', i,
                         '--shards', count, '--output', out / f'export-{i:02d}'], out / f'export-{i:02d}', lane, 1200)
                return dict(shard=i, **r)
            executions = schedule([dict(shard=i) for i in range(count)], lanes, export,
                                  lambda r: progress('exporting-audited-private-streams', r))
            assert len(executions) == count and all(r['ok'] for r in executions), 'Private export failed; no fits'
            data = aggregate_data(plan, out, count)
            admitted = data['admitted']
            if admitted:
                gpu = devices()
                selected = gpu['available'][:min(4, len(lanes))]
                workers = len(selected) if selected else min(4, len(lanes))
                device = 'cuda' if selected else 'cpu'
                save(out / 'fitting-resources.json', dict(device=device, selected=selected, query=gpu,
                    workers=workers, cpuFallbackAllowed=True, unchangedTrainingSpecification=True))
                if selected:
                    r = run(['benchmarks/inventory_learning/device_contracts.py', '--seed', plan['contractSeed'], '--device', 'cuda',
                             '--output', out / 'cuda-contracts.json'], out / 'cuda-contract-worker', 0, 600, selected[0])
                    assert r['ok'] and read(out / 'cuda-contracts.json')['passed']
                progress('training-four-models')
                jobs = [(arm, seed) for seed in plan['fit']['seeds'] for arm in ARMS]
                stop = threading.Event()
                def fitting_lane(lane):
                    rows = []
                    for arm, seed in jobs[lane::workers]:
                        if stop.is_set():
                            break
                        folder = out / f'{arm}-{seed}'
                        r = run(['benchmarks/inventory_learning/fit.py', '--plan', args.plan.resolve(), '--arm', arm,
                                 '--seed', seed, '--output', folder, '--device', device], folder, lane,
                                 plan['fit']['workerWallSeconds'], selected[lane] if selected else None)
                        rows.append(r)
                        progress('training-four-models', r)
                        if not r['ok']:
                            stop.set()
                    return rows
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    records = [r for future in [pool.submit(fitting_lane, i) for i in range(workers)] for r in future.result()]
                save(out / 'training-executions.json', records)
                assert len(records) == 4 and all(r['ok'] for r in records), 'Training failed; test remains sealed'
                trained = True
                selected_models = {}
                for arm, seed in jobs:
                    result = read(out / f'{arm}-{seed}' / 'result.json')
                    chosen = min(result['epochs'], key=lambda x: (x['validationPostNll'], x['epoch']))
                    assert chosen == result['selected'] and sha(ROOT / chosen['checkpoint']) == chosen['sha256']
                    selected_models[f'{arm}-{seed}'] = chosen
                save(out / 'selected-before-test.json', selected_models)
                verify()
                progress('evaluating-sealed-models')
                def evaluate(item, lane):
                    arm, seed, decoder = item['arm'], item['seed'], item['decoder']
                    folder = out / f'evaluate-{arm}-{seed}-{decoder}'
                    return run(['benchmarks/inventory_learning/evaluate.py', '--plan', args.plan.resolve(), '--arm', arm,
                                '--seed', seed, '--decoder', decoder, '--output', folder], folder, lane, 3600)
                evaluation_jobs = [dict(arm=a, seed=s, decoder=d) for a, s in jobs
                                   for d in (('inventory', 'raw') if a == 'raw_train' else ('inventory',))]
                records = schedule(evaluation_jobs, lanes[:6], evaluate,
                                   lambda r: progress('evaluating-sealed-models', r))
                assert len(records) == 6 and all(r['ok'] for r in records)
                progress('independent-likelihood-and-statistical-review')
                r = run(['benchmarks/inventory_learning/review.py', '--plan', args.plan.resolve(), '--output', out / 'review'],
                        out / 'review', 0, 3600)
                assert r['ok']
                review = read(out / 'review/result.json')
                assert review['integrityPassed']
                scientific = review['scientificGatePassed']
            failed = False
        except BaseException as exc:
            save(out / 'failure.json', dict(error=repr(exc)))
            raise
        finally:
            after = {p: sha(ROOT / p) for p in pins}
            save(out / 'inputs-after.json', after)
            provenance = after == pins
            failed |= not provenance
            if (out / 'data-index.json').exists():
                data = read(out / 'data-index.json')
                for row in data['games'] + data['excluded']:
                    for stream in row['streams']:
                        if sha(ROOT / stream['path']) != stream['sha256']:
                            failed = True
                            provenance = False
            progress('failed' if failed else 'completed')
            save(out / 'terminal.json', dict(failed=failed, provenancePassed=provenance, trainingAdmitted=admitted,
                realGameModelTrained=trained, scientificGatePassed=scientific, seconds=time.monotonic()-start,
                strengthEvidence=False, defaultChanged=False, automaticGames=False))
            assert provenance


if __name__ == '__main__':
    main()
