"""Independent Python path scoring; no sampler feature/probability adapter."""
from collections import Counter, OrderedDict
import hashlib
import math

import chess
from research.history_particles import FowBoard, observation, fow_moves, outcome, position_key
from benchmarks.public_policy.private_stream import Stream


class Auditor:
    def __init__(self, private, scorer=None):
        self.private = private
        self.side = private['side']=='white'
        self.scorer = scorer
        self.prefix = OrderedDict()

    def check(self, actions, expected=None):
        board=FowBoard();counts=Counter([position_key(board)])
        views={True:[observation(board,True)],False:[observation(board,False)]}
        enemy=Stream('black' if self.side else 'white');value=0.;prefix=()
        assert len(actions)==len(self.private['observations'])-1
        assert views[self.side][0]==self.private['observations'][0]
        for ply,action in enumerate(actions):
            assert outcome(board,counts) is None
            legal=sorted(m.uci() for m in fow_moves(board));assert action in legal
            features=enemy.observe(observation(board,not self.side),180.)
            if board.turn==self.side:
                assert features is None
                assert self.private['ownMoves'][str(ply+1)]==action
            else:
                assert features is not None and features['legal']==legal
                if prefix in self.prefix:
                    probabilities=self.prefix[prefix];self.prefix.move_to_end(prefix)
                else:
                    probabilities=self.scorer.probabilities(features) if self.scorer else {m:1/len(legal) for m in legal}
                    self.prefix[prefix]=probabilities
                    if len(self.prefix)>4096:self.prefix.popitem(last=False)
                value+=math.log(probabilities[action]);enemy.record(action)
            board.push(chess.Move.from_uci(action));counts[position_key(board)]+=1
            for color in (True,False):views[color].append(observation(board,color))
            assert views[self.side][-1]==self.private['observations'][ply+1]
            prefix+=(action,)
        if self.private['liveEndpoint']:assert outcome(board,counts) is None
        result=dict(actions=list(actions),fen=board.fen(en_passant='fen',promoted=True),
            whiteViews=views[True],blackViews=views[False],logTarget=value,
            pathId=hashlib.sha256(' '.join(actions).encode()).hexdigest())
        if expected is not None:
            assert abs(result['logTarget']-expected['logTarget'])<1e-8
            assert {k:v for k,v in result.items() if k!='logTarget'}=={
                k:v for k,v in expected.items() if k!='logTarget'}
        return result


def enumerate_uniform(private):
    """Exact support for short qualification fixtures, independently from native."""
    side=private['side']=='white';end=len(private['observations'])-1
    stack=[(FowBoard(),Counter([position_key(FowBoard())]),())];outputs=[]
    while stack:
        board,counts,actions=stack.pop();depth=len(actions)
        if depth==end:
            if not private['liveEndpoint'] or outcome(board,counts) is None:outputs.append(actions)
            continue
        if outcome(board,counts) is not None:continue
        legal=sorted(fow_moves(board),key=lambda m:m.uci())
        if board.turn==side:legal=[m for m in legal if m.uci()==private['ownMoves'][str(depth+1)]]
        for move in legal:
            child=board.copy(stack=False);child.push(move)
            if observation(child,side)!=private['observations'][depth+1]:continue
            seen=counts.copy();seen[position_key(child)]+=1
            stack.append((child,seen,actions+(move.uci(),)))
        if len(stack)+len(outputs)>100000:raise RuntimeError('Exact fixture protective bound')
    return outputs
