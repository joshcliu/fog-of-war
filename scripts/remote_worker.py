"""Private Sketch5 job launcher. Invoked by remote_compute.py, never over HTTP."""
import argparse
import ctypes
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / 'results/remote-jobs'
sys.path.insert(0, str(ROOT / 'benchmarks'))
from compute_slot import compute_slot

GPU = 'GPU-f0b57ac4-0f17-b0ce-950e-bbcc657db849'


def process_tree(pid):
    """Keep the system-Python launcher independent of chess/ML dependencies."""
    seen = set(); todo = [pid]; total = 0
    while todo:
        child = todo.pop()
        if child in seen: continue
        seen.add(child)
        try:
            total += int(Path(f'/proc/{child}/statm').read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE')
            todo.extend(map(int, Path(f'/proc/{child}/task/{child}/children').read_text().split()))
        except (FileNotFoundError, ProcessLookupError): pass
    return total, seen


def gpu_run(command, descriptors, folder):
    """User-authorized single-GPU pilot; default CPU jobs retain their old limits.

    CUDA reserves large virtual regions, so this profile caps aggregate observed
    RSS instead of RLIMIT_AS. Polling is a watchdog, not a kernel memory quota.
    The trainer separately caps its CUDA allocator to 8 GiB.
    """
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
        raise RuntimeError('Could not establish owned-descendant cleanup')
    with (ROOT / 'results/.gpu-attacker-slot.lock').open('a+') as gpu_lock:
        fcntl.flock(gpu_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        query = subprocess.check_output(['nvidia-smi', '-i', GPU,
            '--query-gpu=memory.used,utilization.gpu', '--format=csv,noheader,nounits'], text=True)
        memory, utilization = map(int, query.strip().split(','))
        processes = subprocess.check_output(['nvidia-smi',
            '--query-compute-apps=gpu_uuid,pid', '--format=csv,noheader'], text=True)
        if memory > 256 or utilization > 5 or GPU in processes:
            raise RuntimeError('Registered GPU is occupied; no alternate GPU or process eviction')
        child = subprocess.Popen(command, cwd=ROOT, pass_fds=descriptors, start_new_session=True)
        start = time.monotonic(); peak = 0
        try:
            while child.poll() is None:
                rss, _ = process_tree(os.getpid()); peak = max(peak, rss)
                if rss > 32 * 1024**3:
                    raise RuntimeError('GPU pilot aggregate RSS exceeded 32 GiB')
                if time.monotonic() - start > 6 * 3600:
                    raise TimeoutError('GPU pilot reached six-hour hard stop')
                time.sleep(1)
            return child
        finally:
            # Referee bots use their own sessions. Kill only still-live descendants
            # that remain in our tree, including on normal trainer exit.
            _, owned = process_tree(os.getpid())
            groups = {child.pid}
            for pid in owned:
                try: groups.add(os.getpgid(pid))
                except ProcessLookupError: pass
            groups.discard(os.getpgrp())
            for sig in (signal.SIGTERM, signal.SIGKILL):
                for group in groups:
                    try: os.killpg(group, sig)
                    except ProcessLookupError: pass
                if sig == signal.SIGTERM:
                    try: child.wait(timeout=5)
                    except subprocess.TimeoutExpired: pass
            child.wait()
            save(folder / 'resources.json', {'gpuUuid': GPU, 'peakAggregateRssBytes': peak,
                'elapsedSeconds': time.monotonic()-start, 'watchdogGiB': 32,
                'hardWallSeconds': 21600, 'initialGpuMemoryMiB': memory})


def save(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def status():
    rows = []
    for p in sorted(JOBS.glob('*/state.json')):
        row = json.loads(p.read_text())
        live = False
        if row.get('pid'):
            try:
                os.kill(row['pid'], 0)
                # Do not count a zombie or an unrelated reused PID as our worker.
                cmd = Path(f"/proc/{row['pid']}/cmdline").read_bytes()
                live = b'remote_worker.py' in cmd and row['id'].encode() in cmd
            except (ProcessLookupError, FileNotFoundError, PermissionError):
                # An old job's PID can now belong to another account. That
                # process is not our worker; don't abort the whole status list.
                pass
        row['processPresent'] = live
        if row['status'] in ('queued', 'running') and not live:
            row['status'] = 'interrupted; inspect logs before resuming'
        rows.append(row)
    return {'host': os.uname().nodename, 'checkedAt': now(), 'jobs': rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['status', 'launch', 'worker'])
    p.add_argument('id', nargs='?')
    p.add_argument('--managed-lock', action='store_true')
    p.add_argument('--gpu-pilot', action='store_true')
    p.add_argument('command', nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.action == 'status':
        print(json.dumps(status(), indent=2)); return
    if not args.id or not all(c.isalnum() or c in '-_' for c in args.id):
        p.error('Use a simple, unique job id')
    command = args.command
    # REMAINDER keeps these flags after the id; consume them explicitly.
    while command and command[0] in ('--managed-lock', '--gpu-pilot'):
        setattr(args, command[0][2:].replace('-', '_'), True); command = command[1:]
    if command and command[0] == '--':
        command = command[1:]
    if not command:
        p.error('A command is required after --')
    folder = JOBS / args.id
    if args.action == 'launch':
        folder.mkdir(parents=True, exist_ok=False)
        save(folder / 'request.json', {'id': args.id, 'command': command,
             'managedLock': args.managed_lock, 'gpuPilot': args.gpu_pilot, 'submittedAt': now()})
        with (folder / 'run.log').open('ab') as log:
            child = subprocess.Popen([sys.executable, str(Path(__file__)), 'worker', args.id,
                *(['--managed-lock'] if args.managed_lock else []),
                *(['--gpu-pilot'] if args.gpu_pilot else []), '--', *command],
                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=True, close_fds=True)
        print(json.dumps({'id': args.id, 'pid': child.pid, 'log': str(folder / 'run.log')}))
        return
    state = {'id': args.id, 'pid': os.getpid(), 'host': os.uname().nodename,
             'command': command, 'status': 'queued', 'startedAt': now(),
             'cpuAffinity': [126, 127, 254, 255], 'addressSpaceLimitGiB': 8}
    save(folder / 'state.json', state)
    try:
        if args.gpu_pilot:
            if args.managed_lock:
                raise ValueError('GPU pilot must use the parent-owned compute lock')
            state.update(cpuAffinity=list(range(120,128))+list(range(248,256)),
                         addressSpaceLimitGiB=None, aggregateRssWatchdogGiB=32, gpuUuid=GPU)
            os.environ.update(CUDA_VISIBLE_DEVICES=GPU, FOW_GPU_PILOT='1')
        os.sched_setaffinity(0, state['cpuAffinity'])
        os.nice(10)
        if not args.gpu_pilot:
            resource.setrlimit(resource.RLIMIT_AS, (8 * 1024**3, 8 * 1024**3))
        os.environ.update(OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2',
                          UV_CACHE_DIR=str(ROOT / '.cache/uv'))
        # Holds sources stable through builds and games; uploads must take it too.
        with (ROOT / 'results/.source-slot.lock').open('a+') as source_lock:
            fcntl.flock(source_lock, fcntl.LOCK_EX)
            state.update(status='running', checkedAt=now()); save(folder / 'state.json', state)
            if args.managed_lock:
                result = subprocess.run(command, cwd=ROOT, pass_fds=(source_lock.fileno(),))
            else:
                with compute_slot('remote: ' + args.id) as fd:
                    descriptors = (fd, source_lock.fileno())
                    result = (gpu_run(command, descriptors, folder) if args.gpu_pilot else
                              subprocess.run(command, cwd=ROOT, pass_fds=descriptors))
            state.update(status='completed' if result.returncode == 0 else 'failed',
                         exitCode=result.returncode, completedAt=now())
    except BaseException as error:
        state.update(status='failed', error=repr(error), completedAt=now())
        raise
    finally:
        save(folder / 'state.json', state)


if __name__ == '__main__':
    main()
