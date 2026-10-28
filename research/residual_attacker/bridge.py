"""Persistent C++ incumbent with a private-input Python move correction."""
import argparse
import json
import select
import subprocess
import sys
import time
from pathlib import Path
import chess
import numpy as np
import torch
from .policy import ROOT, Memory, candidate_rows, decide, load_model

INCUMBENT = ROOT/'results/sketch5-2026-10-25/incumbent/reference/assets'
OUT = ROOT/'results/sketch5-residual-attacker-2026-10-26'


def native_command(seed, metrics, training=False, candidate=False):
    assets = OUT/'candidate/reference/assets' if candidate else INCUMBENT
    argv = [str(assets/'obscuro'),'--engine',str(assets/'stockfish14'),
        '--mode','research','--seconds','1','--worlds','64' if training else '256',
        '--capacity','1000000','--retained-worlds','4096','--recovery-checkpoints','0',
        '--seed',str(seed),'--metrics',str(metrics)]
    if training: argv += ['--rounds','32','--serial']
    if candidate: argv += ['--residual-offer']
    return argv


class Bridge:
    def __init__(self, model, seed, side, base, increment, folder, training=False, enabled=True):
        self.model=model;self.memory=Memory(side);self.rng=np.random.default_rng(seed^0x798026)
        self.enabled=enabled;self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.metrics=(self.folder/'metrics.jsonl').open('x')
        self.trace=(self.folder/'decisions.jsonl').open('x')
        self.stderr=(self.folder/'native-stderr.txt').open('x')
        self.child=subprocess.Popen(native_command(seed,self.folder/'native-metrics.jsonl',training,True),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,bufsize=0)
        self.buffer=b''
        self.send('fow');self.send(f'{"w" if side else "b"} {base} {increment}')
        if self.read(15)!='ready':raise ValueError('Native handshake failed')

    def send(self,line):
        self.child.stdin.write((line+'\n').encode());self.child.stdin.flush()

    def read(self,timeout):
        end=time.monotonic()+max(.01,timeout)
        while b'\n' not in self.buffer:
            left=end-time.monotonic()
            if left<=0 or not select.select([self.child.stdout],[],[],max(0,left))[0]:
                raise TimeoutError('Native residual protocol deadline')
            block=self.child.stdout.read(65536)
            if not block:raise ValueError('Native residual process exited')
            self.buffer+=block
        line,self.buffer=self.buffer.split(b'\n',1)
        return line.decode().strip()

    def observe(self,view):
        self.memory.observe(view);self.send(view)

    def move(self,remaining, forced=None):
        started=time.monotonic()
        # Leave a small part of the existing clock for inference and the commit
        # handshake. The C++ search remains capped at its ordinary one second.
        self.send(str(max(0.,remaining-.02) if self.enabled else remaining))
        line=self.read(remaining+.5)
        if not line.startswith('offer '):raise ValueError('Missing native offer')
        offer=json.loads(line[6:])
        row=candidate_rows(offer,self.memory)
        active=self.enabled and remaining-(time.monotonic()-started)>.05
        if not active:
            row={'features':row['features'][:1],'moves':row['moves'][:1]}
        index,metadata=decide(self.model,row,self.rng,active)
        if forced is not None:
            # Only integration tests may force another *offered* move. This is
            # absent from the protocol exposed to gameplay and training callers.
            index=row['moves'].index(forced)
        chosen=row['moves'][index]
        self.send('commit '+chosen)
        ack=self.read(max(.01,remaining-(time.monotonic()-started))+.5)
        if ack!='move '+chosen:raise ValueError('Native committed a different move')
        self.memory.record(chess.Move.from_uci(chosen))
        metric={**offer,'move':chosen,'clockAtPrompt':remaining,'decisionSeconds':time.monotonic()-started,
            'residualEnabled':active,'residualOverride':chosen!=offer['baseline'],
            'residualCandidates':len(row['moves']),'nativeDecisionSeconds':offer['decisionSeconds']}
        self.metrics.write(json.dumps(metric)+'\n');self.metrics.flush()
        record={**metadata,'features':row['features'].tolist(),'moves':row['moves'],
            'offer':offer,'enabled':active,'move':chosen}
        self.trace.write(json.dumps(record)+'\n');self.trace.flush()
        return chess.Move.from_uci(chosen),record

    def close(self):
        if self.child.poll() is None:
            self.child.stdin.close()
            try:self.child.wait(timeout=5)
            except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
        self.metrics.close();self.trace.close();self.stderr.close()
        if self.child.returncode:raise RuntimeError(f'Native bridge exit {self.child.returncode}')


def main():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--disabled',action='store_true');args=p.parse_args()
    torch.set_num_threads(1)
    model=load_model(args.model)
    if sys.stdin.readline().strip()!='fow':raise ValueError('Missing FOW handshake')
    side,base,increment=sys.stdin.readline().split()
    bridge=Bridge(model,args.seed,side=='w',float(base),float(increment),args.output,enabled=not args.disabled)
    try:
        print('ready',flush=True)
        for raw in sys.stdin:
            line=raw.strip()
            if len(line)==64 and set(line)<=set('?-PNBRQKpnbrqk'):bridge.observe(line)
            else:
                move,_=bridge.move(float(line));print('move '+move.uci(),flush=True)
    finally:bridge.close()


if __name__=='__main__':main()
