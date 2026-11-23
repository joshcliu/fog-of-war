"""Suspend the production supervisor only at a clean turn boundary."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
from types import SimpleNamespace

from benchmarks.v5_deadline_reserve import player


def replace(source, old, new):
    if source.count(old)!=1:
        raise ValueError("Unexpected frozen source near "+old[:70])
    return source.replace(old,new)


def make_controller(source):
    # The queue, standby, stale-answer handling, deadline, accounting, and private
    # messages all run the original source. Only the external I/O is adapted.
    body=source[source.index("    queued=deque()"):source.index("\n\nif __name__")]
    body=replace(body,"seq=0;actual=forced='-';views=[]","seq,actual=context;forced='-';views=[]")
    body=replace(body,"print('ready',flush=True)","response=None")
    body=replace(body,"for raw in sys.stdin:","while True:\n            raw=yield response\n            response=None")
    body=replace(body,"print('move '+choice,flush=True)",
                 "response=(row,(seq,actual) if busy is None and not queued else None)")
    scope=vars(player).copy()
    exec("def control(args,brain,standby,context):\n    metrics=None\n"+body,scope)
    return scope["control"]


class ChildWorker(player.Worker):
    def __init__(self, sock, pid):
        self.sock=sock
        self.proc=SimpleNamespace(pid=pid,stdin=sock.makefile("wb",buffering=0),stdout=sock.makefile("rb",buffering=0))
        self.buf=bytearray()
        self.stopped=False
        self.closed=False

    def pause(self):
        # The clone belongs to the original native worker, so waitpid is
        # reserved for that parent. Confirm SIGSTOP before stopping its engines.
        os.kill(self.proc.pid,signal.SIGSTOP)
        end=time.monotonic()+1
        path=Path(f"/proc/{self.proc.pid}/status")
        while "\nState:\tT" not in path.read_text():
            if time.monotonic()>end:
                raise RuntimeError("clone did not stop")
            time.sleep(.001)
        for pid in self.children():
            try: os.kill(pid,signal.SIGSTOP)
            except ProcessLookupError: pass
        self.stopped=True

    def close(self):
        if self.closed:return
        self.closed=True
        try: os.killpg(self.proc.pid,signal.SIGKILL)
        except ProcessLookupError: pass
        self.proc.stdin.close();self.proc.stdout.close();self.sock.close()


def copy_worker(worker):
    if worker.buf or worker.stopped:
        raise RuntimeError("non-quiescent input")
    with tempfile.TemporaryDirectory(prefix="fow-") as tmp, socket.socket(socket.AF_UNIX) as listener:
        path=tmp+"/seat"
        listener.bind(path);listener.listen(1);listener.settimeout(45)
        worker.send(("LABSNAP "+path+"\n").encode())
        parent=worker.read(time.monotonic()+45)
        if not parent: raise RuntimeError("native snapshot timed out")
        conn,_=listener.accept()
        clone=ChildWorker(conn,parent["pid"])
        try:
            receipt=clone.read(time.monotonic()+45)
            if parent!=receipt: raise RuntimeError("native fork receipts differ")
            return clone,receipt
        except BaseException:
            clone.close()
            raise


class Seat:
    def __init__(self, function, args, side, workers=None, context=(0,"-")):
        self.function,self.args,self.side=function,args,side
        self.workers=[];self.gen=None
        try:
            if workers is None:
                self.workers.append(player.Worker(args,args.role,side))
                if args.role=="candidate":
                    self.workers.append(player.Worker(args,"standby",side))
            else:self.workers=workers
            self.context=context
            self.gen=function(args,self.workers[0],self.workers[1] if len(self.workers)>1 else None,context)
            assert next(self.gen) is None
        except BaseException:
            self.close()
            raise

    def move(self, views, bank):
        for view in views:
            assert self.gen.send(view) is None
        row,self.context=self.gen.send(str(bank))
        return row

    def snapshot(self, actual=None):
        if self.context is None:raise RuntimeError("busy supervisor")
        seq,action=self.context
        if actual is not None:
            if self.args.role!="candidate" or action=="-":raise RuntimeError("action already recorded")
            action=actual
        workers=[];receipts=[]
        try:
            for worker in self.workers:
                clone,receipt=copy_worker(worker);workers.append(clone)
                receipts.append(receipt["signature"])
            return Seat(self.function,self.args,self.side,workers,(seq,action)),dict(seq=seq,actual=action,workers=receipts)
        except BaseException:
            for worker in workers:worker.close()
            raise

    def extend(self):
        self.workers[0].send(b"LABCOMPARE\n")
        if self.workers[0].read(time.monotonic()+5)!={"armed":True}:raise RuntimeError("comparison not armed")

    def close(self):
        try:
            if self.gen:self.gen.close()
        finally:
            for worker in self.workers:
                worker.close()
