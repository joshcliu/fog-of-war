"""Reduce scheduled time for an owned diagnostic process group, never other jobs.

This is a wall-deadline sensitivity experiment, not CPU hardware or gVisor
emulation. The worker and its evaluator are stopped together.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from benchmarks.misty_rules_baselines.turn_isolation import owned_snapshot


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2)+'\n')


def handshake(folder):
    folder = Path(folder)
    save(folder/'ready.json', dict(pid=os.getpid(), group=os.getpgrp()))
    end = time.monotonic()+15
    while not (folder/'go').exists():
        if time.monotonic() > end:
            raise TimeoutError('Diagnostic supervisor did not release worker')
        time.sleep(.002)


def run(command, folder, fraction, period=.06, timeout=90):
    assert fraction in (1., 1./3.) and period == .06
    folder = Path(folder); events = []; stopped = False; process = None
    prior = signal.getsignal(signal.SIGTERM)

    def terminate(*_):
        raise InterruptedError('Supervisor terminated; clean up owned worker group')

    signal.signal(signal.SIGTERM, terminate)
    try:
        with (folder/'worker.stdout').open('x') as stdout, (folder/'worker.stderr').open('x') as stderr:
            process = subprocess.Popen(command, stdout=stdout, stderr=stderr, start_new_session=True)
            end = time.monotonic()+timeout
            while not (folder/'ready.json').exists():
                if process.poll() is not None: raise RuntimeError('Worker exited before readiness')
                if time.monotonic() > end: raise TimeoutError('Worker readiness timeout')
                time.sleep(.01)
            ready = json.loads((folder/'ready.json').read_text())
            assert ready == dict(pid=process.pid, group=process.pid)
            snapshot = owned_snapshot(process)
            assert snapshot and all(p['group'] == process.pid for p in snapshot)
            save(folder/'initial-processes.json', snapshot)
            (folder/'go').write_text('go\n')
            start = time.monotonic(); first_stop = True
            while process.poll() is None and not (folder/'done').exists():
                if time.monotonic() > end: raise TimeoutError('Diagnostic worker deadline')
                time.sleep(period*fraction)
                if fraction == 1. or process.poll() is not None or (folder/'done').exists(): continue
                os.killpg(process.pid, signal.SIGSTOP); stopped = True
                began = time.monotonic()
                events.append(dict(operation='stop', at=began))
                if first_stop:
                    until = time.monotonic()+1
                    while True:
                        snapshot = owned_snapshot(process)
                        if snapshot and all('T' in p['state'] or 'Z' in p['state'] for p in snapshot): break
                        if time.monotonic() > until: raise RuntimeError('Owned group failed to stop')
                    save(folder/'stopped-processes.json', snapshot); first_stop = False
                # Account for the independent first-stop audit within the off interval.
                time.sleep(max(0., period*(1-fraction)-(time.monotonic()-began)))
                os.killpg(process.pid, signal.SIGCONT); stopped = False
                events.append(dict(operation='resume', at=time.monotonic()))
            process.wait(timeout=10)
            assert process.returncode == 0, f'Worker failed: {process.returncode}'
            assert (folder/'done').exists()
            stop_seconds = sum(b['at']-a['at'] for a,b in zip(events[::2],events[1::2]))
            report = dict(passed=True, fraction=fraction, periodSeconds=period,
                elapsedSeconds=time.monotonic()-start, stoppedSeconds=stop_seconds,
                pauses=len(events)//2, workerPid=process.pid, events=events,
                arenaEquivalent=False)
            save(folder/'duty.json', report)
            return report
    finally:
        if process is not None and process.poll() is None:
            if stopped:
                try: os.killpg(process.pid, signal.SIGCONT)
                except ProcessLookupError: pass
            try: os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL); process.wait()
        # A normal worker closes its evaluator before publishing done. On failure
        # kill any remaining descendants in its unique session as well.
        if process is not None:
            try: os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError: pass
        save(folder/'duty-events.json', events)
        signal.signal(signal.SIGTERM, prior)
