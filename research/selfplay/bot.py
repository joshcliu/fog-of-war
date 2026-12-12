"""CPU deployment interface for frozen self-play checkpoints; no search fallback."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import numpy as np
import torch

from .model import Policy
from .private import PrivateStream, pad_actions


def load(path):
    checkpoint=torch.load(path,map_location='cpu',weights_only=True)
    model=Policy(memory_size=checkpoint.get('memorySize',128))
    model.load_state_dict(checkpoint['state'],strict=True)
    if not all(torch.isfinite(p).all() for p in model.parameters()):
        raise ValueError('Nonfinite checkpoint')
    model.eval()
    return model


def main():
    p=argparse.ArgumentParser(); p.add_argument('--model',type=Path,required=True)
    p.add_argument('--seed',type=int,required=True); a=p.parse_args()
    torch.set_num_threads(1)
    model=load(a.model); rng=np.random.default_rng(a.seed)
    if sys.stdin.readline().strip()!='fow': raise ValueError('Expected FOW protocol header')
    header=sys.stdin.readline().split()
    if len(header)!=3 or header[0] not in ('w','b'): raise ValueError('Expected color and clock header')
    stream=PrivateStream(header[0]=='w'); hidden=model.initial_state(1)
    event=None; spatial=None; observation_seconds=0.
    print(json.dumps({'event':'startup','modelSha256':hashlib.sha256(a.model.read_bytes()).hexdigest(),
                      'seed':a.seed,'policy':'private-history-selfplay','search':False}),file=sys.stderr,flush=True)
    print('ready',flush=True)
    with torch.no_grad():
        for raw in sys.stdin:
            line=raw.strip()
            if len(line)==64 and set(line)<=set('?-PNBRQKpnbrqk'):
                begin=time.perf_counter(); event=stream.observe(line)
                x=torch.from_numpy(np.stack([event.features]))
                hidden,spatial=model.observe(x,hidden)
                observation_seconds+=time.perf_counter()-begin
                continue
            clock=float(line)
            if not math.isfinite(clock) or clock<=0: raise ValueError('Invalid clock prompt')
            if event is None or not event.own_turn: raise ValueError('Move prompt at wrong private-stream phase')
            begin=time.perf_counter()
            actions,mask=pad_actions([event])
            logits,value=model.decision(hidden,spatial,torch.from_numpy(actions),torch.from_numpy(mask))
            probabilities=logits.softmax(-1)[0].numpy().astype(np.float64); probabilities/=probabilities.sum()
            choice=int(rng.choice(len(event.moves),p=probabilities)); move=event.moves[choice]
            stream.record_move(move)
            distribution=torch.distributions.Categorical(logits=logits)
            print(json.dumps({'event':'decision','ply':stream.count-1,'move':move,
                'legalActions':len(event.moves),'value':float(value[0]),
                'entropy':float(distribution.entropy()[0]),'probability':float(probabilities[choice]),
                'observationComputeSeconds':observation_seconds,
                'decisionSeconds':time.perf_counter()-begin,'clockAtPrompt':clock,
                'source':'recurrent_policy','fallback':False}),file=sys.stderr,flush=True)
            observation_seconds=0.
            print('move '+move,flush=True)


if __name__=='__main__': main()
