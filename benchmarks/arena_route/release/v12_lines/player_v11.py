"""Keep a legal reply ready while a persistent native v5 worker catches up."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time


class Worker:
    def __init__(self, args, role, side):
        self.proc = subprocess.Popen([args.brain,role,side,str(args.seed),args.engine,str(args.rounds)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.buf = bytearray()
        self.stopped = False
        if self.proc.stdout.readline() != b'READY\n':
            raise RuntimeError(f'{role} startup failed')

    def send(self, wire):
        # At most one outstanding request and less than 512 bytes per message.
        self.proc.stdin.write(wire)

    def read(self, end):
        while b'\n' not in self.buf:
            left = end-time.monotonic()
            if left<=0 or not select.select([self.proc.stdout],[],[],min(left,10000))[0]:
                return None
            data=os.read(self.proc.stdout.fileno(),65536)
            if not data:
                raise RuntimeError('native worker exited')
            self.buf.extend(data)
        line, _, tail = self.buf.partition(b'\n')
        self.buf=tail
        return json.loads(line)

    def children(self):
        # Only our own worker and its UCI children. Remain in the referee's
        # process group so terminal cleanup and between-turn isolation cover all.
        p=Path(f'/proc/{self.proc.pid}/task')
        ids=set()
        for t in p.glob('*/children'):
            try: ids.update(map(int,t.read_text().split()))
            except FileNotFoundError: pass
        return ids

    def pause(self):
        os.kill(self.proc.pid,signal.SIGSTOP)
        os.waitpid(self.proc.pid,os.WUNTRACED)
        for pid in self.children():
            try: os.kill(pid,signal.SIGSTOP)
            except ProcessLookupError: pass
        self.stopped=True

    def resume(self):
        if self.stopped:
            for pid in self.children():
                try: os.kill(pid,signal.SIGCONT)
                except ProcessLookupError: pass
            os.kill(self.proc.pid,signal.SIGCONT)
            self.stopped=False

    def close(self):
        if self.proc.poll() is None:
            self.resume()
            self.proc.stdin.close()
            try: self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()


def wire(seq,actual,forced,bank,end,views):
    wire_end=time.clock_gettime(time.CLOCK_MONOTONIC)+(end-time.monotonic())
    return ('\n'.join([f'{seq} {actual} {forced} {bank:.9f} {wire_end:.9f} {len(views)}',*views])+'\n').encode()


def play(args):
    if input()!='fow':raise ValueError('missing header')
    side,_,_=input().split()
    brain=Worker(args,args.role,side)
    standby=Worker(args,'standby',side) if args.role=='candidate' else None
    metrics=open(args.metrics,'a',buffering=1) if args.metrics else None
    queued=deque();busy=None;seq=0;actual=forced='-';views=[]
    try:
        print('ready',flush=True)
        for raw in sys.stdin:
            line=raw.strip()
            if len(line)==64:views.append(line);continue
            if line.startswith('prefix ') and args.laboratory:
                forced=line.split()[1];continue
            bank=float(line);started=time.monotonic();seq+=1
            prefix=forced!='-'
            unlimited=prefix or standby is None
            # Expensive work stops early enough to freeze workers and flush stdout.
            hard=started+(1800 if unlimited else max(0.,bank-min(2.,bank*.25)))
            packet=wire(seq,actual,forced,bank,hard,views)
            if standby:
                standby.send(packet)
                standby_result=standby.read(started+max(.01,bank))
                if standby_result is None:raise RuntimeError('standby unavailable before bank')
                choice=standby_result['choice']
            else:choice=None
            queued.append((seq,packet))
            brain.resume()
            info={};source='deadline';stale=0
            while time.monotonic()<hard:
                if busy is None:
                    busy,request=queued.popleft()
                    brain.send(request)
                answer=brain.read(hard)
                if answer is None:break
                if answer['seq']!=busy:raise RuntimeError('out-of-order reply')
                busy=None
                if answer['seq']!=seq:
                    stale+=1;continue
                info=answer
                if answer['choice']!='-':
                    choice=answer['choice'];source='prefix' if prefix else 'search'
                else:source='empty' if answer.get('empty') else 'searchDeadline'
                break
            if busy is not None:brain.pause()
            if choice is None:raise RuntimeError('plain bot returned no move')
            # Only this action is fed back. A late worker suggestion has no effect.
            actual='-' if prefix or not standby else choice
            forced='-';views=[]
            row=dict(**info,move=choice,decisionSource=source,decision=seq,
                     discardedStale=stale,backlog=len(queued)+int(busy is not None),
                     bank=bank,replySeconds=time.monotonic()-started)
            print('move '+choice,flush=True)
            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)
    finally:
        if metrics:metrics.close()
        brain.close()
        if standby:standby.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--brain',required=True);p.add_argument('--engine',required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--metrics');p.add_argument('--rounds',default=0,type=int)
    p.add_argument('--role',choices=['plain','candidate'],default='candidate');p.add_argument('--laboratory',action='store_true')
    play(p.parse_args())
