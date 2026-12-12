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


# ---- Opening lines (FOW_OPENING_LINES=1) -------------------------------------------------------------------
# A handful of scripted first moves that put the queen on a line to the enemy king from a square the opponent
# usually cannot see: the a4-e8 or a5-e1 diagonal once the opponent's d-pawn has left it, or the e-file behind a
# pawn exchange. If the opponent's reply leaves the king capturable the referee ends the game; if not, the queen
# stands on a sound square and the search takes over. Every move is checked against our own view (the squares a
# piece passes must be seen empty) and the line is dropped for good the first time a condition fails.
FILES = 'abcdefgh'


def at(view, square):
    return view[FILES.index(square[0]) + 8 * (int(square[1]) - 1)]


def clear(view, squares):
    return all(at(view, s) == '-' for s in squares.split())


class OpeningLines:
    WHITE = (('a3', .35), ('a4', .25), ('b', .40))
    BLACK = (('e', .50), ('d', .50))

    def __init__(self, side, seed):
        import random
        self.white = side[0] == 'w'
        pick = random.Random(seed ^ 0x5EED11E5).random()
        self.line = None
        for name, share in (self.WHITE if self.white else self.BLACK):
            self.line = name
            if pick < share:
                break
            pick -= share
        self.own = []
        self.active = True
        self.seen_d4 = False

    def mine(self, view, square, piece):
        return at(view, square) == (piece.upper() if self.white else piece.lower())

    def theirs(self, view, square):
        symbol = at(view, square)
        return symbol.isalpha() and symbol.isupper() != self.white

    def propose(self, view):
        """The line's next move if its conditions hold in this view, else None (and the line ends)."""
        if not self.active:
            return None
        move = self.white_move(view) if self.white else self.black_move(view)
        if move is None:
            self.active = False
        return move

    def played(self, move):
        if self.active:
            self.own.append(move)

    def white_move(self, v):
        n, own = len(self.own), self.own
        if n == 0:
            return 'd2d4' if self.mine(v, 'd2', 'p') and clear(v, 'd3 d4') else None
        if own[0] != 'd2d4' or not self.mine(v, 'd4', 'p'):
            return None
        if n == 1:
            if self.line == 'a3':
                return 'c2c3' if self.mine(v, 'c2', 'p') and clear(v, 'c3') else None
            return 'c2c4' if self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
        queen_home = self.mine(v, 'd1', 'q')
        if n == 2 and self.line == 'a3' and own[1] == 'c2c3':
            # d5 no longer seen means our pawn cannot step there: the d-file in front of the king has been left
            return 'd1a4' if queen_home and at(v, 'd5') == '?' and clear(v, 'c2 b3 a4') else None
        if n == 2 and own[1] == 'c2c4' and self.mine(v, 'c4', 'p') and at(v, 'd5') == 'p':
            if self.line == 'a4':
                return 'd1a4' if queen_home and clear(v, 'c2 b3 a4') else None
            return 'd1b3' if queen_home and clear(v, 'c2 b3') else None
        if n == 3 and self.line == 'b' and own[2] == 'd1b3':
            return 'b3e3' if self.mine(v, 'b3', 'q') and clear(v, 'c3 d3 e3') else None
        if n == 4 and self.line == 'b' and own[3] == 'b3e3':
            ready = (self.mine(v, 'e3', 'q') and self.mine(v, 'c4', 'p') and clear(v, 'e4 e5')
                     and at(v, 'e6') == 'p' and at(v, 'd5') == 'p')
            return 'c4d5' if ready else None
        return None

    def black_move(self, v):
        n, own = len(self.own), self.own
        if self.line == 'e':
            if n == 0:
                return 'c7c5' if self.mine(v, 'c7', 'p') and clear(v, 'c6 c5') else None
            if not self.mine(v, 'c5', 'p'):
                return None
            self.seen_d4 = self.seen_d4 or at(v, 'd4') == 'P'
            if n == 1:
                return 'e7e6' if self.mine(v, 'e7', 'p') and clear(v, 'e6') else None
            queen_ready = self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5')
            if n == 2:
                if self.mine(v, 'e6', 'p') and at(v, 'd5') == 'P':
                    return 'e6d5'
                return 'd8a5' if queen_ready and self.seen_d4 else None
            if n == 3 and own[2] == 'e6d5':
                return 'd8a5' if queen_ready else None
            return None
        if n == 0:
            return 'c7c6' if self.mine(v, 'c7', 'p') and clear(v, 'c6') else None
        if n == 1:
            return 'd7d5' if self.mine(v, 'd7', 'p') and clear(v, 'd6 d5') else None
        if n == 2:
            return 'd8a5' if self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5') else None
        return None


def wire(seq,actual,forced,bank,end,views):
    wire_end=time.clock_gettime(time.CLOCK_MONOTONIC)+(end-time.monotonic())
    return ('\n'.join([f'{seq} {actual} {forced} {bank:.9f} {wire_end:.9f} {len(views)}',*views])+'\n').encode()


def play(args):
    if input()!='fow':raise ValueError('missing header')
    side,_,_=input().split()
    brain=Worker(args,args.role,side)
    standby=Worker(args,'standby',side) if args.role=='candidate' else None
    metrics=open(args.metrics,'a',buffering=1) if args.metrics else None
    lines=OpeningLines(side,args.seed) if standby and os.environ.get('FOW_OPENING_LINES','0')=='1' else None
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
            # A scripted opening move replaces the search's; the worker is told what was played next turn.
            scripted=lines.propose(views[-1]) if lines and views else None
            if scripted:choice=scripted;source='line'
            if lines:lines.played(choice)
            # Only this action is fed back. A late worker suggestion has no effect.
            actual='-' if prefix or not standby else choice
            forced='-';views=[]
            if lines and (scripted or seq==1):info=dict(info,openingLine=lines.line)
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
