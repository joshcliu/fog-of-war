"""Owned descendants, including subprocesses launched by worker threads."""
import os
from pathlib import Path


def process_tree(pid):
    seen=set();todo=[pid];total=0
    while todo:
        child=todo.pop()
        if child in seen:continue
        seen.add(child);base=Path('/proc')/str(child)
        try:
            total+=int((base/'statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
            # Linux records a fork under its calling task, not necessarily the
            # process's main thread. Fits are launched by ThreadPoolExecutor.
            for task in (base/'task').iterdir():
                try:todo.extend(map(int,(task/'children').read_text().split()))
                except (FileNotFoundError,ProcessLookupError):pass
        except (FileNotFoundError,ProcessLookupError):pass
    return total,seen


def contracts():
    """Exercise a live thread-created child; do not touch unrelated processes."""
    from concurrent.futures import ThreadPoolExecutor
    import subprocess
    import sys
    import threading
    ready=threading.Event();release=threading.Event();holder={}
    def launch():
        child=subprocess.Popen([sys.executable,'-c',
            'import sys; print("ready",flush=True); sys.stdin.read()'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        holder['child']=child
        try:
            assert child.stdout.readline().strip()=='ready'
            ready.set();release.wait(timeout=10)
        finally:
            child.stdin.close();child.wait(timeout=5);child.stdout.close()
    with ThreadPoolExecutor(max_workers=1)as pool:
        task=pool.submit(launch)
        try:
            assert ready.wait(timeout=5),'Thread child startup failed'
            child=holder['child'];rss,owned=process_tree(os.getpid())
            assert os.getpid() in owned and child.pid in owned
            own=int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
            assert rss>own,'Descendant memory was not counted'
        finally:release.set()
        task.result()
    return dict(passed=True,threadCreatedChildIncluded=True,descendantRssIncluded=True)
