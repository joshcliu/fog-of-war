"""Actual subprocess/pipe failure checks, without games or model fitting."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.ipc import Recorder,Sender


def payloads():
    return [(json.dumps(dict(index=i,payload='x'*9700),separators=(',',':'))+'\n').encode()for i in range(60)]


def child(address,mode):
    sender=Sender(address)
    if mode=='blocked':
        def terminate(*args):raise SystemExit(0)
        signal.signal(signal.SIGTERM,terminate)
    try:
        for row in payloads():sender.append(row)
        print('ready',flush=True)
        sys.stdin.read()
    finally:
        if mode=='blocked':
            signal.signal(signal.SIGTERM,signal.SIG_IGN)
            print('cleanup-blocked',flush=True)
            time.sleep(30)
        sender.close()


def ready(proc,expected):
    with selectors.DefaultSelector()as selector:
        selector.register(proc.stdout,selectors.EVENT_READ)
        assert selector.select(5),'Child handshake timeout'
        assert proc.stdout.readline().strip()==expected


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path)
    p.add_argument('--child');p.add_argument('--mode',choices=['normal','kill','blocked']);a=p.parse_args()
    if a.child:child(a.child,a.mode);return
    assert a.output and not a.output.exists()
    folder=a.output.with_suffix('.artifacts');folder.mkdir(exist_ok=False);checks=[]
    for mode in ['normal','kill','blocked']:
        recorder=Recorder(folder/(mode+'.jsonl'))
        with (folder/(mode+'.stderr')).open('x')as err:
            proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),
                '--child',str(recorder.address),'--mode',mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=err,text=True,start_new_session=True)
            try:
                ready(proc,'ready')
                if mode=='normal':proc.stdin.close()
                else:
                    if mode=='blocked':
                        os.killpg(proc.pid,signal.SIGTERM);ready(proc,'cleanup-blocked')
                    os.killpg(proc.pid,signal.SIGKILL)
                code=proc.wait(timeout=5.5)
                assert code==(0 if mode=='normal'else -signal.SIGKILL)
            finally:
                if proc.poll()is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                if not proc.stdin.closed:proc.stdin.close()
                proc.stdout.close()
        result=recorder.finish();expected=b''.join(payloads())
        assert recorder.path.read_bytes()==expected and result['records']==60 and result['bytes']==len(expected)
        assert not (folder/(mode+'.stderr')).read_text()
        checks.append(mode+'-preserves-60-complete-records')
    first=b'{"x":1}\n'
    for mode,error,parts,limits in [
        ('truncated',ValueError,[first,b'{"incomplete":'],{}),
        ('malformed',json.JSONDecodeError,[first,b'{bad}\n'],{}),
        ('record-limit',BufferError,[first,b'{"long":"'+b'x'*64+b'"}\n'],dict(maximum_record=32)),
        ('total-limit',BufferError,[first,first],dict(maximum_bytes=len(first)))]:
        recorder=Recorder(folder/(mode+'.jsonl'),**limits);sender=Sender(recorder.address)
        for part in parts:sender.socket.sendall(part)
        sender.close()
        try:recorder.finish()
        except error:pass
        else:raise AssertionError(mode+' unexpectedly passed')
        assert recorder.path.read_bytes()==first
        checks.append(mode+'-rejected-with-prefix-preserved')
    recorder=Recorder(folder/'sender-bounds.jsonl');sender=Sender(recorder.address,maximum_bytes=len(first),maximum_record=len(first))
    sender.append(first)
    for record in [first,b'{"long":1234567}\n']:
        try:sender.append(record)
        except BufferError:pass
        else:raise AssertionError('Sender bound not enforced')
    sender.close();recorder.finish();assert recorder.path.read_bytes()==first;checks.append('sender-bounds-before-send')
    # A stalled parent cannot keep an actor blocked indefinitely.
    with tempfile.TemporaryDirectory(prefix='fow-slow-reader-')as tmp:
        address=str(Path(tmp)/'s');listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        listener.bind(address);listener.listen(1);sender=Sender(address);connection,_=listener.accept()
        sender.socket.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,4096)
        begin=time.monotonic()
        try:
            try:sender.append(b'{"payload":"'+b'x'*131072+b'"}\n')
            except socket.timeout:pass
            else:raise AssertionError('Stalled reader did not exercise timeout')
            assert time.monotonic()-begin<1.
        finally:sender.close();connection.close();listener.close()
    checks.append('stalled-reader-bounded-send')
    report=dict(passed=True,checks=checks,syntheticOnly=True,actorParityQualified=False,
        linuxGameQualification=False,modelTrained=False,artifacts=str(folder),
        hashes={str(q.relative_to(ROOT)):hashlib.sha256(q.read_bytes()).hexdigest()for q in
            [Path(__file__),Path(__file__).with_name('ipc.py'),Path(__file__).with_name('telemetry_ipc.py')]})
    with a.output.open('x')as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
