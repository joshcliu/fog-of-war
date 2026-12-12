"""Independent official-referee oracle for the chronological native ledger."""
from collections import Counter
from copy import deepcopy
import math
import time

import chess
from referee import FowBoard, fow_moves, observation, outcome
from research.move_prior.history import HistoryPrior, transition, logsum
from research.move_prior.forecast import private_view
from benchmarks.private_move_prior.native_forecast_study import provider


def oracle(weights,mode,side,own,binary):
    parents=[(FowBoard(f),math.exp(w)) for f,w in sorted(weights.items())]
    parents=[(b,w) for b,w in parents if outcome(b,Counter()) is None]
    total=sum(w for _,w in parents); result={}
    views=[private_view(b) for b,_ in parents]
    ps=provider(binary,views,time.monotonic()+30)
    for (b,w),view,probs in zip(parents,views,ps,strict=True):
        choices=list(zip(view.moves,probs,strict=True)) if mode=='opponent' else [(own,1.)]
        for uci,p in choices:
            move=chess.Move.from_uci(uci);assert move in fow_moves(b)
            c=b.copy();c.push(move);fen=c.fen(en_passant='xfen',promoted=True)
            label='END' if outcome(c,Counter()) is not None else observation(c,side)
            row=result.setdefault(fen,dict(label=label,mass=[0.,0.,0.],paths=0))
            assert row['label']==label
            row['mass'][0]+=w/total*p;row['mass'][1]+=p/len(parents)
            row['mass'][2]+=1/(len(parents)*len(choices));row['paths']+=1
    return result


def compare(actual,expected):
    assert actual['supported'];rows={s['fen']:s for s in actual['states']}
    assert rows.keys()==expected.keys()
    for fen,row in rows.items():
        e=expected[fen];assert row['label']==e['label'] and row['paths']==e['paths']
        assert max(abs(math.exp(x)-y) for x,y in zip(row['logMass'],e['mass'],strict=True))<2e-12


def run(kernel,policy,seed):
    checks=[];counts=[]
    fixtures=[
        'k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1',
        '7k/P7/8/8/8/8/7p/4K3 w - - 0 1',
        '7k/8/8/8/8/8/8/K7 w - - 99 1']
    for f in fixtures:
        b=FowBoard(f);weights={b.fen(en_passant='xfen',promoted=True):0.};side=not b.turn
        actual=transition(kernel,'opponent',side,observation(b,side),weights,None,time.monotonic()+10)
        compare(actual,oracle(weights,'opponent',side,None,policy));counts.append(len(actual['states']))
    checks.append('official transitions and private native priors match independent Python referee on four special-rule fixtures')
    b=FowBoard(fixtures[0]);c=b.copy();c.push_uci('e5d6')
    actual=transition(kernel,'opponent',False,observation(b,False),{b.fen(en_passant='xfen',promoted=True):0.},None,time.monotonic()+10)
    row=next(s for s in actual['states'] if s['fen']==c.fen(en_passant='xfen',promoted=True))
    assert row['label']=='END' and outcome(c,Counter())[1]=='King capturable'
    checks.append('legal en passant that exposes the moving king is terminal under the qualified arena referee')
    terminal=FowBoard('8/8/8/8/8/8/8/4Kk2 w - - 0 1')
    stopped=transition(kernel,'opponent',False,observation(terminal,False),
        {terminal.fen(en_passant='xfen',promoted=True):0.},None,time.monotonic()+10)
    assert not stopped['supported'] and 'states' not in stopped
    checks.append('receipt of a continuing turn excludes already terminal king-capturable parents')
    # Each public transcript below is supplied one observation at a time. Only
    # the oracle fixture producer sees the hidden move used to make that view.
    initial='k7/1r6/8/8/8/8/8/7K b - - 0 1';truth=FowBoard(initial)
    ledger=HistoryPrior(True,kernel,seed,initial_fen=initial)
    independent={truth.fen(en_passant='xfen',promoted=True):0.};sequence=[]
    for hidden,own in [('b7b6','h1g1'),('b6b5','g1h1')]:
        expected=oracle(independent,'opponent',True,None,policy)
        receipt=ledger.prepare(time.monotonic()+10);assert receipt.supported
        stored=deepcopy(ledger.pending[0].log_distributions)
        receipt.log_distributions['cumulative']['OTHER']=0.
        assert ledger.pending[0].log_distributions==stored
        try:ledger.observe('wrong',observation(truth,True),time.monotonic()+10)
        except ValueError:pass
        else:raise AssertionError('stale token accepted')
        truth.push_uci(hidden);view=observation(truth,True)
        expected={f:s for f,s in expected.items() if s['label']==view}
        norm=sum(s['mass'][0] for s in expected.values())
        independent={f:math.log(s['mass'][0]/norm) for f,s in expected.items()}
        got=ledger.observe(receipt.token,view,time.monotonic()+10);assert got['supported']
        assert ledger.weights.keys()==independent.keys()
        assert max(abs(ledger.weights[f]-independent[f]) for f in independent)<1e-10
        try:ledger.observe(receipt.token,view,time.monotonic()+10)
        except ValueError:pass
        else:raise AssertionError('duplicate token accepted')
        expected=oracle(independent,'own',True,own,policy)
        truth.push_uci(own);view=observation(truth,True)
        expected={f:s for f,s in expected.items() if s['label']==view}
        norm=sum(s['mass'][0] for s in expected.values())
        independent={f:math.log(s['mass'][0]/norm) for f,s in expected.items()}
        assert ledger.own(own,view,time.monotonic()+10)['supported']
        assert ledger.weights.keys()==independent.keys()
        assert max(abs(ledger.weights[f]-independent[f]) for f in independent)<1e-10
        sequence.append(dict(endpoint=ledger.ply,worlds=len(ledger.weights),scores=got['scores']))
    checks.extend(['two hidden-turn/own-turn cycles match independent cumulative path oracle',
        'sealed receipt cannot mutate pending evidence','stale and duplicate observations rejected'])
    assert any(abs(x['scores']['cumulative']['logLoss']-x['scores']['one_step']['logLoss'])>1e-6 for x in sequence)
    checks.append('cumulative likelihood survives a turn boundary rather than resetting to one-step')
    # Uniform support truncation is independent of likelihood scores.
    left=HistoryPrior(True,kernel,seed,cap=2,initial_fen=initial)
    right=HistoryPrior(True,kernel,seed,cap=2,initial_fen=initial)
    label='?'*64
    states=[dict(fen=str(i),label=label,logMass=[-math.log(8)]*3) for i in range(8)]
    tilted=deepcopy(states);tilted[0]['logMass'][0]=math.log(.9)
    for s in tilted[1:]:s['logMass'][0]=math.log(.1/7)
    assert left._private_update(states,label,time.monotonic()+10)['supported']
    assert right._private_update(tilted,label,time.monotonic()+10)['supported']
    assert left.weights.keys()==right.weights.keys() and len(left.weights)==2
    assert abs(logsum(left.weights.values()))<1e-10 and abs(logsum(right.weights.values()))<1e-10
    before=deepcopy(right.weights)
    assert not right._private_update(states,label,1.,clock=lambda:2.)['supported'] and right.weights==before
    checks.extend(['uniform cap retains identical support despite different likelihoods','late posterior is never partially committed'])
    b=FowBoard(initial);other=FowBoard('k7/5r2/8/8/8/8/8/7K b - - 0 1')
    weights={b.fen(en_passant='xfen',promoted=True):0.,other.fen(en_passant='xfen',promoted=True):-1000.}
    result=transition(kernel,'opponent',True,observation(b,True),weights,None,time.monotonic()+10)
    assert result['supported'] and min(s['logMass'][0] for s in result['states'])<-900
    checks.append('log-space path masses preserve possibilities below floating probability underflow')
    expired=transition(kernel,'opponent',True,observation(b,True),weights,None,time.monotonic()-1)
    assert not expired['supported'] and 'states' not in expired
    checks.append('expired operation publishes no partial forecast')
    black=HistoryPrior(False,kernel,seed)
    assert black.prepare(time.monotonic()+10).supported
    white=HistoryPrior(True,kernel,seed)
    try:white.prepare(time.monotonic()+10)
    except ValueError:pass
    else:raise AssertionError('wrong side prepared opponent forecast')
    checks.append('standard initial turn order enforced for both sides')
    return dict(passed=True,checks=checks,specialRuleStateCounts=counts,sequence=sequence,
        noHistoricalData=True,gameplayChanged=False,syntheticOnly=True)
