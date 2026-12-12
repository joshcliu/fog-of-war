"""Independent Python rules and probability checks for fixed-lag twisting."""
from collections import Counter, OrderedDict
import math
import chess
from benchmarks.history_particles.review import audit as structural, FowBoard, fow_moves, observation, outcome, position_key
from research.history_particles import normalized


class PythonBridge:
    def __init__(self, private, floor=.01):
        self.private=private; self.side=private['side']=='white'
        self.end=len(private['observations'])-1; self.floor=floor; self.cache={}

    def allowed(self, board, counts, ply):
        if observation(board,self.side)!=self.private['observations'][ply]: return False
        return (ply==self.end and not self.private['liveEndpoint']) or not outcome(board,counts)

    def value(self, board, counts, ply):
        if ply==self.end: return 1.
        key=(board.fen(en_passant='fen',promoted=True),frozenset(counts.items()),ply)
        if key in self.cache: return self.cache[key]
        # Recursively enumerate exactly up to one hidden action; recorded own
        # actions on either side of it have probability one, never a legal prior.
        def visit(b,c,t,hidden):
            if t==self.end: return 1.
            if outcome(b,c): return 0.
            if b.turn!=self.side and hidden: return 1.
            legal=fow_moves(b)
            if b.turn==self.side:
                action=chess.Move.from_uci(self.private['ownMoves'][str(t+1)])
                moves=[action] if action in legal else []; prior=1.
            else:
                moves=legal; prior=1/len(legal) if legal else 0.
            total=0.
            for move in moves:
                child=b.copy(stack=False); child.push(move)
                next_counts=c.copy(); next_counts[position_key(child)]+=1
                if self.allowed(child,next_counts,t+1):
                    total+=prior*visit(child,next_counts,t+1,hidden or b.turn!=self.side)
            return total
        result=self.floor+(1-self.floor)*visit(board,counts,ply,False)
        self.cache[key]=result; return result

    def choices(self, board, counts, ply):
        legal=sorted(m.uci() for m in fow_moves(board)); choices=[]
        moves=[self.private['ownMoves'][str(ply+1)]] if board.turn==self.side else legal
        for action in moves:
            if action not in legal: continue
            child=board.copy(stack=False); child.push(chess.Move.from_uci(action))
            c=counts.copy(); c[position_key(child)]+=1
            if not self.allowed(child,c,ply+1): continue
            # Frozen native sampler's next-known-own-action restriction.
            if board.turn!=self.side and ply+2<=self.end:
                own=chess.Move.from_uci(self.private['ownMoves'][str(ply+2)])
                if own not in fow_moves(child): continue
                follow=child.copy(stack=False); follow.push(own)
                cc=c.copy(); cc[position_key(follow)]+=1
                if not self.allowed(follow,cc,ply+2): continue
            choices.append((action,child,c))
        return legal,choices


def audit(private, export, initial=chess.STARTING_FEN, check_probabilities=True):
    result=structural(private,export,initial)
    bridge=export.get('bridge')
    if bridge is None: return result
    assert bridge['targetUnchanged'] and bridge['endpointPotential']==1.
    checker=PythonBridge(private,bridge['positiveFloor'])
    assert len(bridge['generations'])==len(export['generations'])
    for rows,g in zip(bridge['generations'],export['generations']):
        assert rows['ply']==g['ply']; logs=[]
        for r in rows['rows']:
            assert 0 < r['parentWeight'] <= 1
            assert checker.floor<=r['parentPotential']<=1 and checker.floor<=r['childPotential']<=1
            value=math.log(r['parentWeight'])+r['logP']-r['logQ']
            if bridge['mode']=='twisted': value+=math.log(r['childPotential']/r['parentPotential'])
            assert abs(value-r['unnormalizedLogWeight'])<1e-9
            if rows['ply']==export['targetPly']: assert r['childPotential']==1.
            logs.append(value)
        weights=normalized(logs)
        assert len(weights)==g['survivors']
        if weights:
            assert max(abs(x-y) for x,y in zip(weights,g['normalizedBeforeResampling']))<1e-9
            assert abs(1/sum(x*x for x in weights)-g['ess'])<1e-8
    seen=set(); recomputed=0
    if check_probabilities:
        for row in export['histories']:
            if row['pathId'] in seen: continue
            seen.add(row['pathId']); b=FowBoard(initial); c=Counter([position_key(b)]); log_q=0.
            for ply,action in enumerate(row['actions']):
                legal,choices=checker.choices(b,c,ply)
                assert action in {x[0] for x in choices}
                if b.turn!=checker.side:
                    values=[checker.value(child,cc,ply+1) for _,child,cc in choices]
                    selected=next(i for i,x in enumerate(choices) if x[0]==action)
                    log_q+=math.log(values[selected]/math.fsum(values))
                    recomputed+=len(values)
                b.push(chess.Move.from_uci(action)); c[position_key(b)]+=1
            assert abs(log_q-row['logProposal'])<1e-8
    if not export['resampled'] and export['histories']:
        expected=normalized([h['logTarget']-h['logProposal'] for h in export['histories']])
        assert max(abs(w-h['weight']) for w,h in zip(expected,export['histories']))<1e-9
    return dict(**result,independentProposalChecks=check_probabilities,
                potentialEvaluations=recomputed,telescopingWeights=True)
