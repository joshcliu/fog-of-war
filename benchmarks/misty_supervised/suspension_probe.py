"""Own-process stop-boundary diagnostics; no policy or deadline change."""
import json
import os
from pathlib import Path
import resource
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised import probe
from benchmarks.misty_supervised.transport import Supervisor,owned_processes

def snapshot(pid):
    result={}
    for owner in owned_processes(pid):
        threads={}
        for task in (Path('/proc')/str(owner)/'task').glob('*'):
            entry={}
            for name in ('stat','wchan','syscall','status'):
                try:
                    value=(task/name).read_text()
                    if name=='status':value='\n'.join(x for x in value.splitlines() if x.startswith(('State:','SigPnd:','ShdPnd:','SigBlk:','Threads:','VmRSS:')))
                    entry[name]=value
                except OSError as e:entry[name]=repr(e)
            threads[task.name]=entry
        result[str(owner)]=threads
    return result

class TracedSupervisor(Supervisor):
    def stop(self,end):
        before=time.monotonic();cpu=resource.getrusage(resource.RUSAGE_SELF)
        item=dict(start=before,end=end,remainingSeconds=end-before,turn=getattr(self,'turn',None))
        try:
            result=super().stop(end);item.update(success=True,states=result);return result
        except BaseException as e:
            item.update(success=False,error=repr(e),threadStates=snapshot(self.process.pid));raise
        finally:
            after=resource.getrusage(resource.RUSAGE_SELF)
            item.update(seconds=time.monotonic()-before,parentUserSeconds=after.ru_utime-cpu.ru_utime,
                        parentSystemSeconds=after.ru_stime-cpu.ru_stime)
            with Path(os.environ['SUPERVISOR_STOP_TRACE']).open('a') as f:f.write(json.dumps(item)+'\n')

if __name__=='__main__':
    probe.Supervisor=TracedSupervisor
    probe.main()
