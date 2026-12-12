"""Clone a quiescent external opponent on its private turn boundary (Linux only)."""
import hashlib
import json
import os
import socket
import subprocess
import time

from benchmarks.v5_deadline_reserve.player import Worker
from benchmarks.v6_live_forks.controller import copy_worker


def clone_misty(controller, path):
    # Invoked by a research copy of the frozen v4 adapter. Preserve the Python,
    # Rust and controller state. Neither clone inherits a writable UCI pipe.
    import random
    python_rng = random.getstate()
    leaf = controller.strategy._engine._stockfish
    leaf.close()
    if len(os.listdir("/proc/self/task")) != 1:
        raise RuntimeError("Misty snapshot requires one quiescent thread")
    facts = [controller.history.ply, str(controller.own), controller.enum.digest,
             list(controller.enum.native.stats()), len(controller.enum.events)]
    signature = hashlib.sha256(json.dumps(facts).encode()).hexdigest()
    child = os.fork()
    if not child:
        random.setstate(python_rng)
        os.setpgid(0, 0)
        with socket.socket(socket.AF_UNIX) as new_io:
            new_io.connect(path)
            os.dup2(new_io.fileno(), 0)
            os.dup2(new_io.fileno(), 1)
    leaf._spawn_engine()
    print(json.dumps(dict(pid=child or os.getpid(), signature=signature)), flush=True)


class ExternalSeat:
    def __init__(self, worker):
        self.worker = worker
        self.context = True

    @classmethod
    def start(cls, argv, side, err):
        worker = Worker.__new__(Worker)
        worker.buf = bytearray()
        worker.stopped = False
        worker.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=err, bufsize=0, start_new_session=True)
        seat = cls(worker)
        try:
            worker.send(f"fow\n{side} 180 2\n".encode())
            import select
            if not select.select([worker.proc.stdout], [], [], 50)[0] or worker.proc.stdout.readline() != b"ready\n":
                raise RuntimeError("external fork opponent failed startup")
        except BaseException:
            seat.close()
            raise
        return seat

    def move(self, views, bank):
        self.worker.send(("\n".join([*views, str(bank)]) + "\n").encode())
        reply = self.worker.read(time.monotonic() + max(.01, bank))
        if reply is None:
            return dict(move="0000")  # live.decide charges a wall-clock forfeit first
        return reply

    def snapshot(self, actual=None):
        assert actual is None
        worker, receipt = copy_worker(self.worker)
        return ExternalSeat(worker), {"signature": receipt["signature"]}

    def close(self):
        w = self.worker
        if hasattr(w, "sock"):
            w.close()
        else:
            import signal
            try:
                os.killpg(w.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            w.proc.wait()
            w.proc.stdin.close()
            w.proc.stdout.close()
