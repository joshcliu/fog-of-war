"""Real-controller private replay and scope/interruption qualification."""
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from benchmarks.misty_reachability.local import ROOT, save, sha


def prepare(plan, out):
    folder=out/'private';folder.mkdir();cases=[]
    for spec in plan['cases']:
        replay=json.loads((ROOT/spec['replay']).read_text())
        assert not replay['protocol']['truncated']
        views={};own={}
        for event in replay['protocol']['events']:
            if event['side']!=spec['side'] or event['ply']>spec['ply']:continue
            text=event['text'];ply=event['ply']
            if event['direction']=='input' and len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                assert ply not in views;views[ply]=text
            elif event['direction']=='output' and text.startswith('move ') and ply<spec['ply']:
                assert str(ply) not in own;own[str(ply)]=text.split()[1]
        assert set(views)==set(range(spec['ply']+1))
        assert set(map(int,own))==set(range(int(spec['side']=='black'),spec['ply'],2))
        case=dict(id=spec['id'],side=spec['side'],ply=spec['ply'],
                  observations=[views[p] for p in range(spec['ply']+1)],ownMoves=own)
        path=folder/(spec['id']+'.json');save(path,case)
        cases.append(dict(path=str(path.relative_to(ROOT)),sha256=sha(path)))
    save(out/'private-seal.json',dict(cases=cases,refereeTruthInputs=False))
    return dict(passed=True,cases=len(cases))


def structural():
    from benchmarks.misty_repetition.prefill_controller import Controller
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from fow_chess.cfr import gt_cfr
    from benchmarks.misty_repetition.knowledge import ExactHistory
    off=object.__new__(Controller);off.certified_draws=False
    with patch.object(Parent,'play',return_value=('unchanged',{})) as method:
        assert off.play([],180.,2.,8)==('unchanged',{})
        method.assert_called_once_with([],180.,2.,8)
    on=object.__new__(Controller);on.certified_draws=True
    on.draw_history=ExactHistory(True,complete_origin=True)
    class Stop(Exception):pass
    with patch.object(Parent,'play',side_effect=Stop):
        try:on.play([],180.,2.,8)
        except Stop:pass
        else:raise AssertionError('Did not propagate interruption')
    assert gt_cfr._CERTIFIED_DRAW_HOOK is None and not on.draw_history.witnesses
    return dict(passed=True,defaultOffDelegates=True,exceptionScopeCleared=True,
                noCommitOnException=True)


def probe(plan, index, mode, out):
    import chess
    import fow_bounded as runtime
    from fow_chess.cfr import gt_cfr
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_repetition.prefill_controller import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    manifest=json.loads((ROOT/plan['manifest']).read_text())
    configure(manifest['stockfish'],enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    item=json.loads((ROOT/plan['output']/'private-seal.json').read_text())['cases'][index]
    assert sha(ROOT/item['path'])==item['sha256']
    feature=json.loads((ROOT/item['path']).read_text());side=feature['side']=='white'
    from benchmarks.misty_repetition.controller import Controller as PassiveController
    cls=PassiveController if mode=='passive' else Controller
    c=Parent(side,plan['seed']+index) if mode=='parent' else cls(
        side,plan['seed']+index,certified_draws=mode not in ('off',))
    start=time.monotonic();preparation_end=start+plan['preparationSeconds']
    last_checkpoint=runtime.checkpoint
    def checkpoint(solution):
        last_checkpoint(solution)
        if mode=='cancel' and solution.iterations>=1:
            runtime.CURRENT.search_deadline=time.monotonic()-.001
    try:
        # Replay each authentic private observation. Past decisions use recorded
        # own moves, not a new policy; complete enumeration is diagnostic setup.
        for ply,text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:
                c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
            if ply%2==int(not side):
                c.enum.advance(min(preparation_end,time.monotonic()+plan['endpointSeconds']))
                assert c.enum.native.finished(),'Private reconstruction unfinished'
                assert not c.enum.native.stats()[4],'Private reconstruction truncated'
                assert c.enum.size>0
                if ply<feature['ply'] and mode not in ('parent','off'):
                    c.draw_history.commit(feature['ownMoves'][str(ply)])
            assert time.monotonic()<preparation_end,'Private replay preparation cap'
        preparation=time.monotonic()-start
        prior_witnesses=len(c.draw_history.witnesses) if mode not in ('parent','off') else None
        prior_counts=dict(c.draw_history.counts) if mode not in ('parent','off') else None
        with patch.object(Path,'read_text',portable_read),patch.object(runtime,'checkpoint',checkpoint):
            move,row=c.play([],180.,2.,1 if mode=='one' else plan['iterations'])
        if mode=='parent':
            assert not hasattr(gt_cfr,'_CERTIFIED_DRAW_HOOK')
        else:
            assert gt_cfr._CERTIFIED_DRAW_HOOK is None
            assert gt_cfr._CERTIFIED_DRAW_PREFILL is None
        assert runtime.CURRENT is None
        assert move in c.history.legal_moves() and row['error'] is None
        assert row['decisionSeconds']<=row['budgetSeconds']+.10
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        audit_decision(row,c.history.current,feature['side']);audit_idle(row)
        if mode=='cancel':
            assert row['searchInterrupted'] and row['iterations']==1
        elif row['source']!='book':
            assert not row['searchInterrupted'] and row['iterations']==(1 if mode=='one' else plan['iterations'])
        sol=c.strategy._engine.last_solution
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
            treeNodes=row['treeNodes'],source=row['source'],endpoint=row['endpoint'],digest=row['digest'],
            policy={m.uci():v for m,v in sol.strategy_at_root.items()} if sol else {},
            values={m.uci():v for m,v in sol.action_values_at_root.items()} if sol else {},
            rng=repr(c.strategy._engine.rng.getstate()),
            risk=row['kingGuard'].get('counts') if row['kingGuard'] else None)
        repetition=row.get('certifiedRepetition')
        if repetition is not None:
            assert repetition['committedMove']==move.uci()
            assert c.draw_context is None and not repetition['supportLost']
            assert repetition['witnesses']==prior_witnesses+(1 if repetition['exactCurrent'] else 0)
            assert c.draw_history.counts.total()==sum(prior_counts.values())+(1 if repetition['exactCurrent'] else 0)
        save(out/'decision.json',row)
        return dict(passed=True,id=feature['id'],mode=mode,fingerprint=fingerprint,
            repetition=repetition,prefill=row.get('drawPrefill'),preparationSeconds=preparation,
            preparationOutsideTurnBudget=True,realStockfish=True,
            priorWitnesses=prior_witnesses,fullUnpreparedTimingTested=False,
            strengthEvidence=False,newGames=0)
    finally:c.close()
