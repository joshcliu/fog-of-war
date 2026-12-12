"""Diagnostic-only byte-preserving UCI relay for an unchanged frozen engine.

Never used in strength games. Records only the owned engine's protocol and
process state; it does not change engine options or answer any UCI command.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time


def child_lifetime():
    parent = os.getppid()
    if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
        os._exit(126)
    if os.getppid() != parent:
        os._exit(126)


def process_snapshot(pid):
    result = dict(pid=pid, threads=[])
    base = Path('/proc') / str(pid)
    for name in ('stat', 'schedstat', 'wchan', 'statm', 'io'):
        try:
            result[name] = (base / name).read_text().strip()
        except OSError as error:
            result[name] = type(error).__name__
    for task in sorted((base / 'task').glob('*')):
        row = dict(tid=int(task.name))
        for name in ('stat', 'schedstat', 'wchan'):
            try:
                row[name] = (task / name).read_text().strip()
            except OSError as error:
                row[name] = type(error).__name__
        result['threads'].append(row)
    return result


def write_all(fd, data):
    while data:
        written = os.write(fd, data)
        if written <= 0:
            raise BrokenPipeError('UCI relay output closed')
        data = data[written:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--trace-dir', type=Path, required=True)
    args = parser.parse_args()
    args.trace_dir.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    with (args.trace_dir / f'engine-{os.getpid()}.jsonl').open('x', buffering=1) as trace:
        def record(kind, **fields):
            trace.write(json.dumps(dict(event=kind, seconds=time.monotonic() - start,
                                        monotonic=time.monotonic(), **fields)) + '\n')

        child = subprocess.Popen([str(args.engine)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
            preexec_fn=child_lifetime)
        record('spawn', pid=child.pid, engine=str(args.engine),
               affinity=sorted(os.sched_getaffinity(child.pid)))
        buffers = {'send': b'', 'receive': b''}
        selector = selectors.DefaultSelector()
        selector.register(0, selectors.EVENT_READ, 'send')
        selector.register(child.stdout, selectors.EVENT_READ, 'receive')
        next_sample = 0.
        try:
            while child.poll() is None:
                now = time.monotonic()
                if now >= next_sample:
                    record('sample', process=process_snapshot(child.pid))
                    next_sample = now + .050
                for key, _ in selector.select(max(0., min(.050, next_sample - time.monotonic()))):
                    direction = key.data
                    data = os.read(key.fd, 8192)
                    if not data:
                        record('eof', direction=direction)
                        return
                    # Log before forwarding: the parent may kill us immediately
                    # after receiving readyok. Instrumentation adds small latency
                    # and is never used in strength games.
                    buffers[direction] += data
                    while b'\n' in buffers[direction]:
                        line, buffers[direction] = buffers[direction].split(b'\n', 1)
                        record(direction, line=line.decode('utf-8', errors='replace'))
                    if len(buffers[direction]) > 65536:
                        raise RuntimeError('Unexpected unbounded UCI line')
                    write_all(child.stdin.fileno() if direction == 'send' else 1, data)
            record('exit', returncode=child.returncode)
        finally:
            selector.close()
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=.2)
                except subprocess.TimeoutExpired:
                    child.kill()
            child.wait(timeout=2)


if __name__ == '__main__':
    main()
