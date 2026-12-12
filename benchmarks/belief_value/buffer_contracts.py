"""Storage contracts only; not frozen-actor parity or a timing qualification."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.telemetry_buffered import Buffer


class Disk:
    def __init__(self,mode='normal'):
        self.mode=mode;self.data=bytearray();self.calls=[];self.writes_allowed=False
    def write(self,value):
        assert self.writes_allowed,'Disk accessed before controller close'
        self.calls.append('write')
        if self.mode=='error':raise OSError('Injected unavailable filesystem')
        if self.mode=='short':return len(value)-1
        self.data.extend(value);return len(value)
    def flush(self):
        assert self.writes_allowed;self.calls.append('flush')
    def close(self):self.calls.append('close')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    disk=Disk();buffer=Buffer(disk,maximum_bytes=6)
    for item in (b'a\n',b'b\n',b'c\n'):buffer.append(item)
    assert not disk.calls and buffer.bytes==6 and len(buffer.records)==3
    try:buffer.append(b'overflow')
    except BufferError:pass
    else:raise AssertionError('Memory overflow was accepted')
    assert buffer.bytes==6 and len(buffer.records)==3 and not disk.calls
    disk.writes_allowed=True;buffer.close();assert bytes(disk.data)==b'a\nb\nc\n'
    calls=list(disk.calls);buffer.close();assert disk.calls==calls
    try:buffer.append(b'late')
    except AssertionError:pass
    else:raise AssertionError('Record accepted after close')
    for mode in ('error','short'):
        broken=Disk(mode);pending=Buffer(broken);pending.append(b'payload\n');broken.writes_allowed=True
        try:pending.close()
        except OSError:pass
        else:raise AssertionError('Persistence error was hidden')
        assert broken.calls[-1]=='close'
    paths=[Path(__file__),Path(__file__).with_name('telemetry_buffered.py'),Path(__file__).with_name('telemetry.py')]
    report=dict(passed=True,contracts=['no-turn-io','exact-ordered-bytes','bounded-memory',
        'overflow-retains-prior-records','idempotent-close','reject-after-close','disk-errors-surface','short-writes-surface'],
        hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},
        actorParityQualified=False,remoteTimingQualified=False,modelTrained=False)
    with args.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
