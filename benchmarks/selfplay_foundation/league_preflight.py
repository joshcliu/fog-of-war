"""Bounded private-history opponent-pool preflight, never a playing checkpoint."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n'); temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert os.environ.get('FOW_GPU_PILOT') == '1'
    assert os.environ.get('CUDA_VISIBLE_DEVICES') == plan['resources']['gpuUuid']
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    for name in ('.source-slot.lock', '.compute-slot.lock'):
        with (ROOT / 'results' / name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock')
    output = ROOT / plan['output']; output.mkdir(exist_ok=False)
    save(output / 'protocol.json', plan)
    started = time.monotonic(); progress = dict(status='preflight', strengthEvidence=False)

    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
        save(output / 'progress.json', progress)

    def verify():
        for path, digest in plan['hashes'].items():
            if sha(ROOT / path) != digest: raise ValueError('Changed source/input: ' + path)
        if time.monotonic() - started >= plan['wallSeconds']: raise TimeoutError('Preflight wall guard')

    try:
        verify(); record('runtime and contracts')
        freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (output / 'environment.txt').write_text(freeze)
        with (output / 'contracts.stdout').open('x') as stdout, (output / 'contracts.stderr').open('x') as stderr:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_selfplay_league.py', '-v'], cwd=ROOT, stdout=stdout, stderr=stderr,
                timeout=plan['contractTimeoutSeconds'])
        save(output / 'contracts.json', dict(returncode=result.returncode))
        if result.returncode: raise RuntimeError('Opponent-pool contracts failed')
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.episodes import state_digest, save_private_batch, BatchAborted
        from research.selfplay.league import allocate, collect_opponents
        from research.selfplay.learner import audit_behavior, update
        torch.set_num_threads(1); torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False; torch.backends.cudnn.benchmark = False
        torch.set_float32_matmul_precision('highest')
        assert torch.cuda.is_available()
        torch.cuda.set_per_process_memory_fraction(plan['resources']['gpuAllocatorGiB'] * 1024**3 /
            torch.cuda.get_device_properties(0).total_memory)
        model = load(ROOT / plan['warmStart']['path']).cuda().eval()
        snapshots = {row['id']: load(ROOT / row['path']).cuda().eval() for row in plan['snapshots']}
        before = state_digest(model); snapshot_digests = {key: state_digest(value) for key, value in snapshots.items()}
        reports = []
        for spec in plan['batches']:
            verify(); record('collecting ' + spec['id'])
            folder = output / spec['id']; folder.mkdir()
            matches = allocate(spec['seeds'], spec['pastPairs'], list(snapshots), np.random.default_rng(spec['allocationSeed']))
            save(folder / 'request.json', [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in matches])
            try:
                episodes, report = collect_opponents(model, matches, snapshots, 'cuda',
                    plan['maxEpisodePlies'], plan['batchWallSeconds'])
            except BatchAborted as error:
                save(folder / 'failed-collection.json', error.audit); raise
            save(folder / 'collection.json', report); save_private_batch(folder / 'private-histories.npz', episodes)
            replay = audit_behavior(model, episodes, before, 'cuda')
            cpu_model = load(ROOT / plan['warmStart']['path'])
            cpu = audit_behavior(cpu_model, episodes, before, 'cpu', tolerance=plan['maxBehaviorError'])
            save(folder / 'behavior-audit.json', dict(gpu=replay, cpu=cpu))
            reports.append(dict(id=spec['id'], games=len(matches), learnerDecisions=report['learnerDecisions'],
                seconds=report['elapsedSeconds'], behaviorAudit=dict(gpu=replay, cpu=cpu),
                points=sum(g['learnerPoints'] for g in report['games']), trainingMetricOnly=True))
            if spec['diagnosticUpdate']:
                record('diagnostic full recurrent update; never exported for play')
                optimizer = torch.optim.Adam(model.parameters(), lr=.0003)
                begin = time.monotonic()
                result = update(model, optimizer, episodes, before, np.random.default_rng(plan['optimizerSeed']), 'cuda',
                    epochs=4, batch_players=4, lam=.95, clip=.2, entropy_weight=.01, max_kl=.03)
                result['seconds'] = time.monotonic() - begin
                save(folder / 'update.json', result)
                assert result['optimizerSteps'] > 0 and result['afterDigest'] != before
                assert all(state_digest(snapshots[k]) == digest for k, digest in snapshot_digests.items())
                assert all(p.grad is None for snapshot in snapshots.values() for p in snapshot.parameters())
                reports[-1]['updateSeconds'] = result['seconds']
                reports[-1]['optimizerSteps'] = result['optimizerSteps']
            del episodes, cpu_model
        verify()
        save(output / 'gate.json', dict(passed=True, contracts=8, reports=reports,
            snapshotsUnchanged=True, privateActorAndCritic=True, newPlayingCheckpoint=False,
            strengthEvidence=False, elapsedSeconds=time.monotonic() - started))
        record('completed mechanism preflight; training cohort needs separate protocol')
    except BaseException as error:
        progress['error'] = repr(error); record('failed; preserve evidence and stop')
        save(output / 'gate.json', dict(passed=False, error=repr(error), strengthEvidence=False))
        raise


if __name__ == '__main__': main()
