"""Untrained cumulative private-history advisory, separate from the main bot.

The native kernel sees hypothetical boards and the current private observation.
It never sees the next observation. Truncated support is shared by cumulative
and one-step likelihoods; no likelihood pruning or repair is claimed.
"""
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess
import time

import chess
from referee import FowBoard, observation
from .forecast import digest

NAMES=('cumulative','one_step','uniform_actions')


def logsum(values):
    values=list(values)
    if not values:return -math.inf
    top=max(values)
    return top+math.log(math.fsum(math.exp(x-top) for x in values))


def transition(binary, mode, side, current, weights, own_move, deadline, clock=time.monotonic):
    remaining=deadline-clock()
    if remaining<=0:return dict(supported=False,reason='deadline before kernel')
    header=f'{mode} {int(side)} {min(60.,remaining):.12g} {current} {own_move or "-"}'
    wire=header+'\n'+'\n'.join(f'{w:.17g}\t{f}' for f,w in sorted(weights.items()))+'\n'
    try:
        proc=subprocess.run([str(binary)],input=wire,text=True,capture_output=True,
            timeout=max(.001,deadline-clock()),check=True)
    except subprocess.TimeoutExpired:
        return dict(supported=False,reason='deadline in kernel process')
    if proc.stderr:raise ValueError('Unexpected kernel stderr')
    value=json.loads(proc.stdout)
    if clock()>=deadline:return dict(supported=False,reason='deadline reading complete kernel result')
    if value['supported']:
        states=value['states'];assert len({s['fen'] for s in states})==len(states)
        for k in range(3):
            assert all(math.isfinite(s['logMass'][k]) and s['logMass'][k]<=1e-8 for s in states)
            assert abs(logsum(s['logMass'][k] for s in states))<1e-8
    return value


@dataclass(frozen=True)
class Receipt:
    token: str
    endpoint: int
    supported: bool
    log_distributions: dict | None
    reason: str | None


class HistoryPrior:
    def __init__(self, side, binary, seed, cap=4096, *, initial_fen=None):
        if not isinstance(side,bool) or not 1<=cap<=4096:raise ValueError('Invalid ledger configuration')
        self.side=side;self.binary=Path(binary);self.seed=seed;self.cap=cap
        board=FowBoard(initial_fen) if initial_fen else FowBoard()
        self.ply=2*(board.fullmove_number-1)+int(not board.turn)
        self.current=observation(board,side)
        self.weights={board.fen(en_passant='xfen',promoted=True):0.}
        self.prefix=digest(dict(initial=self.current,side=side,ply=self.ply))
        self.pending=None;self.failure=None;self.truncations=[];self.kernel_calls=0
        self.initialMode='synthetic fixture' if initial_fen else 'standard public initial board'

    def _run(self,mode,own,deadline):
        if self.failure:return dict(supported=False,reason=self.failure)
        self.kernel_calls+=1
        return transition(self.binary,mode,self.side,self.current,self.weights,own,deadline)

    def _private_update(self,states,label,deadline,clock=time.monotonic):
        compatible={s['fen']:s['logMass'][0] for s in states if s['label']==label}
        if not compatible:return dict(supported=False,reason='observed successor absent from retained support')
        total=logsum(compatible.values());before=len(compatible);lost=0.
        if before>self.cap:
            seed=int.from_bytes(hashlib.sha256(f'{self.seed}:{self.ply+1}:{self.prefix}'.encode()).digest(),'big')
            kept=random.Random(seed).sample(sorted(compatible),self.cap)
            retained=logsum(compatible[k] for k in kept);lost=-math.expm1(min(0.,retained-total))
            compatible={k:compatible[k] for k in kept};total=retained
        next_weights={k:v-total for k,v in compatible.items()}
        if clock()>=deadline:return dict(supported=False,reason='deadline before atomic posterior commit')
        self.weights=next_weights
        if before>self.cap:self.truncations.append(dict(endpoint=self.ply+1,before=before,after=len(next_weights),discardedModelMass=lost))
        return dict(supported=True,worlds=len(next_weights),beforeCap=before,discardedModelMass=lost)

    def own(self,move,post_observation,deadline):
        if self.pending is not None or (self.ply%2==0)!=self.side:raise ValueError('Own update out of order')
        if len(post_observation)!=64 or not set(post_observation)<=set('PNBRQKpnbrqk?-'):
            raise ValueError('Invalid post-own observation')
        result=self._run('own',move,deadline)
        update=self._private_update(result['states'],post_observation,deadline) if result['supported'] else result
        if not update['supported']:self.failure=update['reason']
        self.ply+=1;self.current=post_observation
        self.prefix=digest([self.prefix,'own',move,post_observation])
        return update

    def prepare(self,deadline):
        if self.pending is not None or (self.ply%2==0)==self.side:raise ValueError('Opponent forecast out of order')
        result=self._run('opponent',None,deadline);distributions=None
        if result['supported']:
            distributions={}
            for k,name in enumerate(NAMES):
                mass=defaultdict(list)
                for s in result['states']:mass[s['label']].append(s['logMass'][k])
                distributions[name]={label:math.log(.99)+logsum(values) for label,values in mass.items()}
                distributions[name]['OTHER']=math.log(.01)
            if time.monotonic()>=deadline:
                result=dict(supported=False,reason='deadline aggregating observation forecast');distributions=None
        token=digest([self.prefix,self.ply+1,result])
        if time.monotonic()>=deadline and result['supported']:
            result=dict(supported=False,reason='deadline sealing observation forecast');distributions=None
            token=digest([self.prefix,self.ply+1,result])
        detached=json.loads(json.dumps(distributions)) if distributions is not None else None
        if time.monotonic()>=deadline and result['supported']:
            result=dict(supported=False,reason='deadline copying sealed receipt');distributions=None;detached=None
            token=digest([self.prefix,self.ply+1,result])
        receipt=Receipt(token,self.ply+1,result['supported'],distributions,result.get('reason'))
        # Caller gets only a detached distribution, never the stored successors.
        self.pending=(receipt,result)
        return Receipt(token,receipt.endpoint,receipt.supported,
            detached,receipt.reason)

    def observe(self,token,next_observation,deadline):
        if self.pending is None or token!=self.pending[0].token:raise ValueError('Stale or duplicate forecast')
        if len(next_observation)!=64 or not set(next_observation)<=set('PNBRQKpnbrqk?-'):
            raise ValueError('Invalid next private observation')
        receipt,result=self.pending
        scores=None
        if receipt.supported:
            scores={name:dict(probability=math.exp(d.get(next_observation,d['OTHER'])),
                logLoss=-d.get(next_observation,d['OTHER']),
                brier=1-2*math.exp(d.get(next_observation,d['OTHER']))+sum(math.exp(2*p) for p in d.values()))
                for name,d in receipt.log_distributions.items()}
        update=self._private_update(result['states'],next_observation,deadline) if result['supported'] else result
        if not update['supported']:self.failure=update['reason']
        self.pending=None;self.ply+=1;self.current=next_observation
        self.prefix=digest([self.prefix,'opponent',next_observation])
        return dict(update,scores=scores,forecastSupported=receipt.supported,endpoint=self.ply)
