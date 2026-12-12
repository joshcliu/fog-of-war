"""A fork family includes two complete actors per seat and their original parents."""
import os
import signal
import subprocess
import time

from benchmarks.guard_monotonic_games import run as bounded
from scripts.learning.process_tree import process_tree

TREE_GIB = 24


def run_logged(command, directory, lane, *, timeout):
    directory.mkdir(parents=True,exist_ok=False)
    bounded.save(directory/"command.json",dict(command=list(map(str,command)),cpuLane=bounded.LANES[lane],
                                                processTreeLimitGiB=TREE_GIB))
    started=time.monotonic()
    peak=0
    with (directory/"stdout.txt").open("x") as stdout, (directory/"stderr.txt").open("x") as stderr:
        child=subprocess.Popen(bounded.pin(lane,command),cwd=bounded.ROOT,stdin=subprocess.DEVNULL,
                               stdout=stdout,stderr=stderr,start_new_session=True)
        try:
            while child.poll() is None:
                rss,_=process_tree(child.pid)
                peak=max(peak,rss)
                if rss>TREE_GIB*1024**3:raise MemoryError("Fork family exceeded 24 GiB RSS")
                if time.monotonic()-started>timeout:raise TimeoutError("Fork family timed out")
                time.sleep(.5)
        except BaseException as exc:
            _,owned=process_tree(child.pid)
            groups={child.pid}
            for pid in owned:
                try:groups.add(os.getpgid(pid))
                except ProcessLookupError:pass
            groups.discard(os.getpgrp())
            for sig in (signal.SIGTERM,signal.SIGKILL):
                for group in groups:
                    try:os.killpg(group,sig)
                    except ProcessLookupError:pass
                if sig==signal.SIGTERM:
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:pass
            child.wait()
            bounded.save(directory/"execution.json",dict(error=repr(exc),peakProcessTreeRssBytes=peak,
                                                        elapsedSeconds=time.monotonic()-started,returncode=child.returncode))
            raise
    result=dict(returncode=child.returncode,elapsedSeconds=time.monotonic()-started,peakProcessTreeRssBytes=peak)
    bounded.save(directory/"execution.json",result)
    return result
