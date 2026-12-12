"""Real-process shutdown check: pending telemetry must survive SIGTERM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--child',action='store_true');a=p.parse_args()
    if a.child:
        from benchmarks.belief_value.telemetry_buffered import Buffer
        from benchmarks.belief_value.graceful_shutdown import install
        handle=a.output.open('xb');buffer=Buffer(handle);install()
        try:
            buffer.append(b'first\n');buffer.append(b'second\n')
            print('ready',flush=True)
            for line in sys.stdin:raise AssertionError('No input expected')
        finally:buffer.close()
        return
    target=a.output.with_suffix('.records');stderr=a.output.with_suffix('.stderr')
    with stderr.open('x')as err:
        proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--child','--output',str(target.resolve())],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,start_new_session=True)
        try:
            with selectors.DefaultSelector()as selector:
                selector.register(proc.stdout,selectors.EVENT_READ)
                assert selector.select(10),'No ready from storage child'
                assert proc.stdout.readline().strip()=='ready'
            assert target.stat().st_size==0
            os.killpg(proc.pid,signal.SIGTERM)
            assert proc.wait(timeout=5.5)==0
        finally:
            if proc.poll()is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
            proc.stdin.close();proc.stdout.close()
    assert target.read_bytes()==b'first\nsecond\n' and not stderr.read_text()
    files=[Path(__file__),Path(__file__).with_name('graceful_shutdown.py'),Path(__file__).with_name('telemetry_buffered.py')]
    report=dict(passed=True,ordinarySigtermDrainsBuffer=True,noPreTerminationDiskWrite=True,
        exactBytes=True,withinRefereeCleanupDeadline=True,
        hashes={str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest()for x in files})
    with a.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
