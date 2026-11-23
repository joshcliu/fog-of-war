"""One private self-play prefix and two continuations; referee truth stays here."""
from collections import Counter
import copy
import gzip
import json
import os
from pathlib import Path
import random
import signal
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import referee

COLORS = ('white', 'black')


class Wire:
    def __init__(self, sock):
        self.sock = sock
        self.reader = sock.makefile('rb')
        self.pid = None

    def send(self, line):
        self.sock.sendall((line+'\n').encode())

    def read(self, seconds):
        self.sock.settimeout(max(.00001, seconds))
        line = self.reader.readline()
        if not line:
            raise RuntimeError('Research host disconnected')
        return line.decode().rstrip('\n')

    def close(self):
        self.reader.close()
        self.sock.close()


class Game:
    def __init__(self):
        self.board = referee.FowBoard()
        self.clocks = [180., 180.]
        self.repetitions = Counter({referee.position_key(self.board): 1})
        self.pending = [[], []]
        self.frames = [referee.make_frame(self.board, self.clocks)]
        self.trace = []
        self.wire_input = [[], []]

    @property
    def seat(self):
        return int(not self.board.turn)

    def prompt(self, wire):
        for i, side in enumerate((True,False)):
            self.pending[i].append(referee.observation(self.board, side))
        seat = self.seat
        bank = self.clocks[seat]
        views = self.pending[seat]
        self.wire_input[seat].extend([*views,str(bank)])
        wire.send('\n'.join([f'{seat} {bank} {len(views)}', *views]))
        self.pending[seat] = []

    def accept(self, line):
        row = json.loads(line.removeprefix('MOVE '))
        move = referee.chess.Move.from_uci(row['move'])
        if move not in referee.fow_moves(self.board):
            return self.forfeit('Illegal move '+row['move'])
        self.trace.append(dict(ply=len(self.frames)-1, side=COLORS[self.seat], **row))
        self.clocks[self.seat] += 2.
        self.board.push(move)
        self.repetitions[referee.position_key(self.board)] += 1
        self.frames.append(referee.make_frame(self.board, self.clocks, row['move']))

    def forfeit(self, reason):
        return dict(result=('0-1','1-0')[self.seat], reason=reason, failedSide=COLORS[self.seat])

    def play(self, wire, limit, *, width=None):
        first = width is not None
        while True:
            if not first:
                terminal = referee.outcome(self.board, self.repetitions)
                if terminal:
                    return dict(result=terminal[0], reason=terminal[1], failedSide=None)
                if len(self.frames)-1 >= limit:
                    return dict(result='*', reason='Study horizon', failedSide=None)
            seat = self.seat
            bank = self.clocks[seat]
            started = time.monotonic()
            if first:
                wire.send(f'GO {width}')
                first = False
            else:
                self.prompt(wire)
            try:
                line = wire.read(bank)
            except TimeoutError:
                self.clocks[seat] = 0.
                return self.forfeit('Time forfeit')
            self.clocks[seat] -= time.monotonic()-started
            if self.clocks[seat] < 0:
                self.clocks[seat] = 0.
                return self.forfeit('Time forfeit')
            if line.startswith('HIT '):
                return dict(hit=int(line.split()[1]))
            if line.startswith('BOT_ERROR '):
                return self.forfeit(line[len('BOT_ERROR '):])
            if not line.startswith('MOVE '):
                raise RuntimeError(line[:200])
            failed = self.accept(line)
            if failed:
                return failed


def close_group(pid):
    if pid:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def log_game(dest, name, game, outcome):
    with gzip.open(dest/(name+'.json.gz'), 'xt', compresslevel=1) as f:
        json.dump(dict(outcome=outcome, frames=game.frames, trace=game.trace, endClocks=game.clocks), f)


def parity(plan, spec, game):
    for i,side in enumerate(('w','b')):
        cmd = [plan['original'], '--mode','reference','--paper-v2','--serial','--rounds',str(spec['rounds']),
               '--worlds',str(spec['roots']),'--capacity',str(spec['cap']),'--overflow-sample',str(spec['small']),
               '--seed',str(spec['seed']+1000000*i),'--engine',plan['stockfish']]
        stream = '\n'.join(['fow',f'{side} 180 2',*game.wire_input[i]])+'\n'
        result = subprocess.run(cmd,input=stream,text=True,capture_output=True,check=True,timeout=120)
        assert result.stdout.splitlines()==['ready', *['move '+f['move'] for f in game.frames[1+i::2]]]


def run(plan, spec, dest):
    sockpairs = [socket.socketpair() for _ in range(2)]
    wires = [Wire(s) for s,_ in sockpairs]
    fds = [s.fileno() for _,s in sockpairs]
    args = [str(ROOT/plan['output']/'fork-host'), *map(str,fds),plan['stockfish'],
            *[str(spec[k]) for k in ('seed','cap','small','rounds','roots')]]
    child = subprocess.Popen(args,pass_fds=fds,start_new_session=True)
    wires[0].pid=child.pid
    for _,s in sockpairs:
        s.close()
    try:
        assert wires[0].read(120)=='READY'
        game=Game()
        prefix=game.play(wires[0],spec['limit'])
        log_game(dest,'prefix',game,prefix)
        if 'hit' not in prefix:
            if spec['stage']=='parity':
                assert len(game.trace)==spec['limit']
                parity(plan,spec,game)
            elif spec['stage']=='safety' or prefix['result']=='*':
                raise RuntimeError('No qualifying safety fork or administrative horizon reached')
            return dict(ok=True, triggered=False, prefix=prefix, plies=len(game.trace))
        assert prefix['hit']==spec['cap']+1
        receipts=[]
        for wire in wires:
            tag,pid,signature=wire.read(120).split(' ',2)
            assert tag=='FORK'
            wire.pid=int(pid)
            receipts.append(signature)
        assert receipts[0]==receipts[1] and wires[0].pid==child.pid and wires[1].pid!=child.pid
        focal=game.seat
        assert list(map(int,receipts[0].split()[:2]))==[focal,prefix['hit']]
        widths=[spec['small'],spec['large']]
        if random.Random(spec['seed']).randrange(2):
            widths.reverse()
        checkpoint=dict(ply=len(game.trace),focal=COLORS[focal],fen=game.board.fen(),clocks=game.clocks,
                        signature=receipts[0],pid=[w.pid for w in wires],widthByBranch=widths,
                        firstToRun=1,threshold=prefix['hit'])
        (dest/'fork.json').write_text(json.dumps(checkpoint)+'\n')
        rows=[]
        for i in (1,0):  # Finish the child before releasing the parent, retaining watchdog ownership.
            branch=copy.deepcopy(game)
            horizon=min(spec['limit'],len(game.trace)+spec.get('after',spec['limit']))
            end=branch.play(wires[i],horizon,width=widths[i])
            log_game(dest,f'branch-{i}',branch,end)
            assert 'hit' not in end and (spec['stage']=='safety' or end['result']!='*')
            post=branch.trace[len(game.trace):]
            if post:
                assert post[0]['overflowUpdates']>=1 and post[0]['firstSampleDigest']
                assert all(r['overflowSampleLimit']==(widths[i] if r['side']==COLORS[focal] else spec['small']) for r in post)
            dig=post[0]['firstSampleDigest'] if post else None
            points={'1-0':float(focal==0),'0-1':float(focal==1),'1/2-1/2':.5,'*':None}[end['result']]
            rows.append(dict(width=widths[i],points=points,**end,postPlies=len(post),firstSampleDigest=dig,
                             moves=[r['move'] for r in post] if spec['stage']=='safety' else None,
                             focalBeliefSeconds=sum(r['beliefSeconds'] for r in post if r['side']==COLORS[focal])))
            if i==1:
                close_group(wires[i].pid)
                wires[i].pid=None
        if all(r['firstSampleDigest'] for r in rows):
            assert rows[0]['firstSampleDigest']==rows[1]['firstSampleDigest']
        if spec['stage']=='safety':
            assert all(r['firstSampleDigest'] and r['postPlies']>=1 for r in rows)
            if spec['small']==spec['large']:
                assert rows[0]['moves']==rows[1]['moves'] and rows[0]['reason']==rows[1]['reason']
        return dict(ok=True,triggered=True,checkpoint=checkpoint,arms=rows)
    finally:
        for w in reversed(wires):
            close_group(w.pid)
            w.close()
        child.wait(timeout=10)


if __name__=='__main__':
    protocol,specfile=map(Path,sys.argv[1:])
    spec=json.loads(specfile.read_text())
    row=run(json.loads(protocol.read_text()),spec,specfile.parent)
    (specfile.parent/'score.json').write_text(json.dumps(dict(**spec,**row))+'\n')
