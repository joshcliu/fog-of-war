"""Full controller probes; one native opt-in, unchanged search and deadlines."""
import hashlib
import json
import os
from pathlib import Path
import time
from unittest.mock import patch


def probe(plan, kind, index, mode, repeat, out):
    from benchmarks.misty_reachability.local import ROOT, save, sha
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_cfr_workspace.controller import routed
    configure(json.loads((ROOT/plan['manifest']).read_text())['stockfish'],enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1',FOW_INFORMATION_COST='0')
    import chess
    from benchmarks.misty_idle_budget.policy import Controller
    spec=plan[kind+'Cases'][index]
    assert sha(ROOT/spec['path'])==spec['sha256']
    data=json.loads((ROOT/spec['path']).read_text())
    side=data['side']=='white' if kind=='fixed' else data['side']
    seed=plan['privateSeed']+index+repeat*100+(1000 if kind=='timed' else 0)
    c=Controller(side,seed)
    enabled=mode in ('on','checkpoint-cancel','root-cancel','one')
    if enabled:c.enum.native.enable_cheap_first()
    try:
        if kind=='fixed':
            for ply in range(data['ply']+1):
                if str(ply-1) in data['ownMoves']:c.own=chess.Move.from_uci(data['ownMoves'][str(ply-1)])
                c.accept([data['observations'][ply]])
            c.enum.advance(time.monotonic()+plan['preparationSeconds'])
            assert c.enum.native.finished() and c.enum.size==data['expectedSize'] and not c.enum.native.stats()[4]
        else:
            assert set(data)=={'side','events'}
            for event in data['events']:
                assert set(event)=={'ply','view','ownMove'}
                if event['ownMove']:c.own=chess.Move.from_uci(event['ownMove'])
                c.accept([event['view']])
            for _ in range(plan['preparationQuanta']):c.enum.native.advance(1.,4096)
            assert c.enum.native.batch_stats()[2]==0,'Preparation hit its deadline'
        fens=c.enum.native.get_by_index(list(range(c.enum.size)))
        before=dict(stats=c.enum.native.stats(),schedule=c.enum.native.scheduling_stats(),
            outputSha256=hashlib.sha256(json.dumps(sorted(fens)).encode()).hexdigest(),
            endpoint=len(c.enum.events),digest=c.enum.digest)
        calls=[]
        cancel='checkpoint' if mode=='checkpoint-cancel' else 'root' if mode=='root-cancel' else None
        iterations=None if kind=='timed' else 1 if mode in ('one','checkpoint-cancel','root-cancel') else plan['iterations']
        with routed(False,calls,cancel),patch.object(Path,'read_text',portable_read):
            move,row=c.play([],180.,2.,iterations)
        save(out/'decision.json',row)
        assert move in c.history.legal_moves() and row['decisionSeconds']<=row['budgetSeconds']+.1
        assert row['endpoint']==before['endpoint'] and row['digest']==before['digest']
        assert row['treeNodes']<=8192 and len(row['roots'])<=32
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        assert row['error'] is None or row['searchInterrupted'],'Unexpected non-deadline controller error'
        audit_decision(row,c.history.current,'white' if side else 'black');audit_idle(row)
        assert c.enum.native.audit_queue()
        if kind=='fixed':
            if mode=='root-cancel':
                assert row['source']=='emergency' and not row['completedPolicyRetained'] and not row['iterations']
            else:
                assert row['source'] in ('search','search_checkpoint') and row['iterations']==iterations
                if mode=='checkpoint-cancel':assert row['completedPolicyRetained'] and row['searchInterrupted']
                else:assert not row['searchInterrupted']
        sol=c.strategy._engine.last_solution if row['source'] in ('search','search_checkpoint') else None
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],treeNodes=row['treeNodes'],
            policy={m.uci():v for m,v in sol.strategy_at_root.items()} if sol else None,
            actionValues={m.uci():v for m,v in sol.action_values_at_root.items()} if sol else None,
            rng=repr(c.strategy._engine.rng.getstate()),source=row['source'],
            snapshot=row['snapshot'],risk={k:v for k,v in (row['kingGuard'] or {}).items() if k!='seconds'})
        return dict(passed=True,mode=mode,kind=kind,index=index,repeat=repeat,seed=seed,before=before,
            fingerprint=fingerprint,workUnits=sum(s['steps'] for s in row['slices']),
            beliefSeconds=row['beliefSeconds'],decisionSeconds=row['decisionSeconds'],
            currentWorlds=row['currentWorlds'],emergency=row['source']=='emergency',
            privateInputsOnly=True,preparationOutsideDecisionBudget=True,newGames=0,strengthEvidence=False)
    finally:c.close()
