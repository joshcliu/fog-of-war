"""Replay private history through the real worker with one declared native stall."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised import probe
from benchmarks.misty_supervised.transport import Supervisor

def supervised(command,**kw):
    command=[str(Path(__file__).with_name('fault_worker.py')) if str(x).endswith('/misty_supervised/worker.py') else x for x in command]
    return Supervisor(command,**kw)

if __name__=='__main__':
    probe.Supervisor=supervised
    probe.main()
