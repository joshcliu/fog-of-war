"""Independent replay, policy scoring and conditional p/q audit.

Does not import the candidate's feature reconstruction or probability adapter.
The frozen model/encoder is shared, but inputs come from an independently replayed
opponent Stream. Rules and lookahead eligibility use the Python course referee.
"""
from collections import Counter,OrderedDict
import hashlib
import json
import math
import chess
from benchmarks.history_particles.review import FowBoard,observation,fow_moves,position_key,outcome
from benchmarks.public_policy.private_stream import Stream
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.learning_model import Policy


class DirectScorer:
    def __init__(self,checkpoint,mixture=.5):
        import torch
        state=torch.load(checkpoint,map_location='cpu',weights_only=True)
        assert state['arm']=='current'
        self.model=Policy('current');self.model.load_state_dict(state['state']);self.model.eval()
        self.mixture=mixture;self.cache=OrderedDict();self.calls=0

    def probabilities(self,feature):
        import torch
        key=json.dumps(feature,sort_keys=True,separators=(',',':'))
        if key in self.cache:
            self.cache.move_to_end(key);return self.cache[key]
        with torch.inference_mode():raw=self.model(*arrays([dict(features=feature)]))[0].double().tolist()
        n=len(feature['legal']);assert len(raw)==n
        weights=[(1-self.mixture)/n+self.mixture*p/math.fsum(raw) for p in raw]
        result=dict(zip(feature['legal'],[p/math.fsum(weights) for p in weights]))
        self.calls+=1;self.cache[key]=result
        if len(self.cache)>4096:self.cache.popitem(last=False)
        return result


def eligible(board,counts,private,ply):
    """ply is the zero-based index of the hidden action being inferred."""
    side=private['side']=='white';obs=private['observations'];result=[]
    for move in sorted(fow_moves(board),key=lambda m:m.uci()):
        child=board.copy(stack=False);child.push(move);seen=counts.copy();seen[position_key(child)]+=1
        if observation(child,side)!=obs[ply+1]:continue
        if ply+1==len(obs)-1 and private['liveEndpoint'] and outcome(child,seen) is not None:continue
        if board.turn!=side and ply+2<len(obs):
            if outcome(child,seen) is not None:continue
            action=chess.Move.from_uci(private['ownMoves'][str(ply+2)])
            if action not in fow_moves(child):continue
            child.push(action);seen[position_key(child)]+=1
            if observation(child,side)!=obs[ply+2]:continue
            if (ply+2<len(obs)-1 or private['liveEndpoint']) and outcome(child,seen) is not None:continue
        result.append(move.uci())
    return result


def audit(private,export,scorer=None,target_mode='uniform'):
    obs=private['observations'];side=private['side']=='white'
    assert export['targetPly']==len(obs)-1
    for generation in export['generations']:
        if generation['survivors']:
            weights=generation['normalizedBeforeResampling']
            assert len(weights)==generation['survivors'] and all(math.isfinite(w) and w>0 for w in weights)
            assert abs(math.fsum(weights)-1)<1e-9
            assert abs(generation['ess']-1/math.fsum(w*w for w in weights))<1e-8
            assert all(0<=i<len(weights) for i in generation.get('ancestors',[]))
    if export['state']!='complete':
        assert not export['histories']
        return dict(passed=True,histories=0,distinctHistories=0,distinctEndpoints=0)
    assert export['completedPlies']==len(obs)-1 and export['histories']
    paths=set();endpoints=set();mass=0.;prefix_scores={}
    for row in export['histories']:
        board=FowBoard();counts=Counter({position_key(board):1})
        views={True:[observation(board,True)],False:[observation(board,False)]};moves={True:{},False:{}}
        enemy=Stream('black' if side else 'white');lp=lq=0.;prefix=()
        assert len(row['actions'])==len(obs)-1 and views[side][0]==obs[0]
        for ply,action in enumerate(row['actions']):
            assert outcome(board,counts) is None
            legal=sorted(m.uci() for m in fow_moves(board));assert action in legal
            feature=enemy.observe(observation(board,not side),180.)
            if board.turn==side:
                assert feature is None and private['ownMoves'][str(ply+1)]==action
            else:
                assert feature is not None and feature['legal']==legal
                if prefix not in prefix_scores:
                    probabilities=scorer.probabilities(feature) if scorer else {m:1/len(legal) for m in legal}
                    compatible=eligible(board,counts,private,ply)
                    assert compatible
                    normalizer=math.fsum(probabilities[m] for m in compatible)
                    prefix_scores[prefix]=(probabilities,compatible,normalizer)
                probabilities,compatible,normalizer=prefix_scores[prefix]
                assert action in compatible
                lp+=math.log(probabilities[action]) if target_mode=='prior' else -math.log(len(legal))
                lq+=math.log(probabilities[action]/normalizer)
                enemy.record(action)
            moves[board.turn][str(ply+1)]=action;board.push(chess.Move.from_uci(action));counts[position_key(board)]+=1
            for color in (True,False):views[color].append(observation(board,color))
            assert views[side][-1]==obs[ply+1];prefix+=(action,)
        if private['liveEndpoint']:assert outcome(board,counts) is None
        assert board.fen(en_passant='fen',promoted=True)==row['fen']
        assert abs(lp-row['logTarget'])<1e-9,(lp,row['logTarget'])
        assert abs(lq-row['logProposal'])<1e-9,(lq,row['logProposal'])
        for color,name in ((True,'white'),(False,'black')):
            assert row[name]==dict(side=name,observations=views[color],ownMoves=moves[color])
        assert hashlib.sha256(' '.join(row['actions']).encode()).hexdigest()==row['pathId']
        assert math.isfinite(row['weight']) and row['weight']>0
        mass+=row['weight'];paths.add(tuple(row['actions']));endpoints.add(row['fen'])
    assert abs(mass-1)<1e-9
    return dict(passed=True,histories=len(export['histories']),distinctHistories=len(paths),distinctEndpoints=len(endpoints),
                exactPrivateReplay=True,targetAndProposalRecomputed=True)
