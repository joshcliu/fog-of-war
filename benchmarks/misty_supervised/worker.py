"""Persistent private Misty state, supervised externally during native stalls."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.transport import parent_death_signal,send,receive

def main():
    p=argparse.ArgumentParser();p.add_argument('--fd',type=int,required=True);p.add_argument('--parent-pid',type=int,required=True)
    p.add_argument('--stockfish',required=True);p.add_argument('--seed',type=int,required=True);p.add_argument('--side',required=True)
    a=p.parse_args();parent_death_signal(a.parent_pid)
    sock=socket.socket(fileno=a.fd);sock.setblocking(False)
    popen=subprocess.Popen;owner=os.getpid()
    def spawn(*args,**kwargs):
        if kwargs.get('preexec_fn') or kwargs.get('start_new_session'):raise ValueError('Unexpected child lifecycle override')
        kwargs['preexec_fn']=lambda:parent_death_signal(owner)
        child=popen(*args,**kwargs)
        if os.getpgid(child.pid)!=os.getpgrp():child.kill();raise RuntimeError('Stockfish escaped worker group')
        return child
    subprocess.Popen=spawn
    from benchmarks.misty_deadline_contract.adapter import configure,Controller
    configure(a.stockfish)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_supervised.publication import install
    runtime.ENABLE_COALESCED_KLUSS=True
    controller=None;request=None;dropped=0
    try:
        controller=Controller(a.side=='white',a.seed)
        def publish(value):
            nonlocal dropped
            packet=dict(type='checkpoint',turn=request['turn'],token=request['token'],ply=controller.history.ply,**value)
            if not send(sock,packet):dropped+=1
        install(runtime,publish)
        original_budget=runtime.budget
        runtime.budget=lambda clock,increment:min(original_budget(clock,increment),max(0.,request['deadline']-time.monotonic()-.06))
        if not send(sock,dict(type='ready')):raise RuntimeError('Cannot publish ready')
        while True:
            import select
            select.select([sock],[],[])
            request=receive(sock)
            if request.get('type')!='turn':raise ValueError('Expected turn request')
            if request['previousMove'] is not None:controller.own=chess.Move.from_uci(request['previousMove'])
            move,row=controller.play(request['observations'],request['clock'],request['increment'])
            if controller.history.ply!=request['ply']:raise ValueError('Private history ply mismatch')
            send(sock,dict(type='done',turn=request['turn'],token=request['token'],ply=row['ply'],move=move.uci(),
                worker=row,droppedPublications=dropped))
    except BaseException as e:
        send(sock,dict(type='error',turn=request['turn'] if request else 0,token=request['token'] if request else '',error=repr(e)))
        raise
    finally:
        if controller is not None:controller.close()

if __name__=='__main__':main()
