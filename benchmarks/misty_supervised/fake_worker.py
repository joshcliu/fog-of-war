"""Controlled native stalls for mechanism tests only; never used in games."""
import argparse
import ctypes
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.transport import parent_death_signal,send,receive

def main():
    p=argparse.ArgumentParser();p.add_argument('--fd',type=int);p.add_argument('--parent-pid',type=int)
    p.add_argument('--library',required=True);p.add_argument('--child',action='store_true');a=p.parse_args()
    parent_death_signal(a.parent_pid);s=socket.socket(fileno=a.fd);s.setblocking(False)
    lib=ctypes.CDLL(a.library);lib.profile_busy_fixture.argtypes=[ctypes.c_uint64];lib.profile_busy_fixture.restype=ctypes.c_uint64
    if a.child:
        owner=os.getpid()
        subprocess.Popen([sys.executable,'-c','import hashlib\nwhile True:hashlib.sha256(b"x"*4096).digest()'],
                         preexec_fn=lambda:parent_death_signal(owner))
    send(s,dict(type='ready'))
    while True:
        select.select([s],[],[]);q=receive(s);f=q['fixture']
        base=dict(turn=q['turn'],token=q['token'],ply=q['ply'])
        if f.get('stale'):send(s,dict(type='checkpoint',turn=q['turn']-1,token='stale',ply=q['ply'],move='a2a3'))
        if f.get('before'):lib.profile_busy_fixture(int(f['before']*1e9))
        if f.get('publish'):send(s,dict(type='checkpoint',**base,move=f['publish'],stage='fixture_complete'))
        if f.get('after'):lib.profile_busy_fixture(int(f['after']*1e9))
        send(s,dict(type='done',**base,move=f.get('done','a2a3'),echoPrevious=q['previousMove'],
                    worker=dict(source=f.get('source','search'))))

if __name__=='__main__':main()
