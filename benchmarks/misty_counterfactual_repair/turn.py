"""Private-input controller checks for the isolated native reach candidate."""
import json
import os
from pathlib import Path
import time
from unittest.mock import patch


def probe(plan, arm, seed, index, out):
    from benchmarks.misty_reachability.local import ROOT, save
    manifest=json.loads((ROOT/plan['manifest']).read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'],enabled=True)
    if arm=='on':os.environ['FOW_EQ_CF_REACH']='1'
    else:assert 'FOW_EQ_CF_REACH' not in os.environ
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    from referee import FowBoard, fow_moves, observation
    calls=[]
    original=runtime.EqProxy
    class Counted(original):
        def __getattr__(self,name):
            method=super().__getattr__(name)
            if name!='equilibrium_pass_reach_weighted':return method
            def call(*a,**kw):
                t=time.monotonic();result=method(*a,**kw);calls.append(time.monotonic()-t)
                return result
            return call
    runtime.EqProxy=Counted
    if index is None:
        c=Controller(False,seed)
        feature=json.loads((ROOT/plan['parityCase']).read_text())
        for event in feature['events'][:4]:
            if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+10.)
        assert c.enum.native.finished() and c.enum.size>32
        clock,iterations=180.,8
    else:
        case=plan['cases'][index];feature=json.loads((ROOT/case['feature']).read_text())
        side=feature['color']=='white';c=Controller(side,seed)
        for ply,text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
        assert c.enum.digest==feature['originSnapshot']['digest']
        legal=sorted(m.uci() for m in c.history.legal_moves())
        for fen in feature['roots']:
            b=FowBoard(fen)
            assert b.turn==side and observation(b,side)==c.history.current
            assert sorted(m.uci() for m in fow_moves(b))==legal
        c.enum=IdleBudgetEnumerator(side,seed,initial_fens=feature['roots'])
        c.strategy._engine.enumerator=c.enum;c.enum.advance(time.monotonic()+.1)
        assert c.enum.native.finished() and c.enum.size==len(feature['roots'])
        clock,iterations=case['clock'],None
    before=dict(snapshot=c.enum.snapshot.__dict__,observation=c.history.current)
    try:
        with patch.object(Path,'read_text',portable_read):
            move,row=c.play([],clock,2.,iterations)
        save(out/'decision.json',row)
        assert not row['error'],row['error']
        assert row['source'] in ('search','search_checkpoint') and move in c.history.legal_moves()
        assert row['snapshot']==before['snapshot']
        assert row['decisionSeconds']<=row['budgetSeconds']+.1
        assert row['treeNodes']<=8192 and len(row['roots'])<=32
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        audit_decision(row,c.history.current,'white' if c.side else 'black');audit_idle(row)
        if index is None:assert row['iterations']==8 and not row['searchInterrupted']
        assert bool(calls)==(arm=='on')
        if calls:assert max(calls)<=.1,'Single pass exceeds declared residual latency gate'
        sol=c.strategy._engine.last_solution
        fingerprint=dict(move=row['move'],roots=row['roots'],iterations=row['iterations'],
            policy={m.uci():p for m,p in sol.strategy_at_root.items()},treeNodes=row['treeNodes'],
            rng=repr(c.strategy._engine.rng.getstate()),riskCounts=row['kingGuard']['counts'],
            riskValues=row['kingGuard']['values'],endpoint=row['endpoint'],digest=row['digest'])
        return dict(passed=True,arm=arm,seed=seed,relativeEndpointOnly=index is not None,
            calls=len(calls),maxCallSeconds=max(calls,default=0.),decisionSeconds=row['decisionSeconds'],
            budgetSeconds=row['budgetSeconds'],fingerprint=fingerprint,strengthEvidence=False)
    finally:c.close();runtime.EqProxy=original
