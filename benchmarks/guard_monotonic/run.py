"""Bounded child execution under the owning study compute lock."""
import os
from pathlib import Path
import signal
import subprocess
import time
from benchmarks.sketch5_parallel import save
from scripts.learning.process_tree import process_tree
ROOT=Path(__file__).resolve().parents[2]
LANES=[]
def pin(lane,command):
    return ['taskset','-c',','.join(map(str,LANES[lane])),*map(str,command)]

def run_logged(command, directory, lane, *, timeout=3600, input_text=None, slot_fd=None):
    directory.mkdir(parents=True, exist_ok=False)
    save(directory/'command.json', {'command':list(map(str,command)), 'cpuLane':LANES[lane]})
    input_path = directory/'input.txt'
    input_path.write_text(input_text or '')
    start = time.monotonic(); peak = 0
    with input_path.open() as source, (directory/'stdout.txt').open('w') as out, (directory/'stderr.txt').open('w') as err:
        child = subprocess.Popen(pin(lane,command),cwd=ROOT,stdin=source,stdout=out,stderr=err,
                                 start_new_session=True,pass_fds=(() if slot_fd is None else (slot_fd,)))
        try:
            while child.poll() is None:
                rss,_ = process_tree(child.pid);peak = max(peak,rss)
                if rss > 2*1024**3:
                    raise MemoryError('Worker process tree exceeded2GiB RSS')
                if time.monotonic()-start > timeout:
                    raise TimeoutError('Worker exceeded registered wall-clock limit')
                time.sleep(.5)
        except BaseException as error:
            # Referee bots start their own sessions, so killing only the referee
            # process group would leave their search engines consuming compute.
            _,owned = process_tree(child.pid);groups={child.pid}
            for pid in owned:
                try: groups.add(os.getpgid(pid))
                except ProcessLookupError: pass
            groups.discard(os.getpgrp())
            for sig in (signal.SIGTERM,signal.SIGKILL):
                for group in groups:
                    try: os.killpg(group,sig)
                    except ProcessLookupError: pass
                if sig==signal.SIGTERM:
                    try: child.wait(timeout=5)
                    except subprocess.TimeoutExpired: pass
            child.wait()
            save(directory/'execution.json',{'error':repr(error),'returncode':child.returncode,
                 'elapsedSeconds':time.monotonic()-start,'peakProcessTreeRssBytes':peak})
            raise
    result = {'returncode':child.returncode,'elapsedSeconds':time.monotonic()-start,'peakProcessTreeRssBytes':peak}
    save(directory/'execution.json',result)
    return result

