"""Locked full-turn contracts for the instance-local native exchange calculation."""
import argparse
import json
import math
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save


def read(path): return json.loads(Path(path).read_text())


def contracts(plan):
    from benchmarks.misty_native_exchange import adapter
    class Delegated(Exception): pass
    calls=[]
    def execute(path,args): calls.append((path,args));raise Delegated
    args=[*adapter.REQUIRED,'--seed',str(plan['paritySeeds'][0])]
    library=str((ROOT/plan['library']).resolve())
    with patch.object(sys,'argv',[adapter.__file__,*args]),patch.object(adapter.os,'execv',execute):
        try:adapter.main()
        except Delegated:pass
        else:raise AssertionError('Default-off did not delegate')
    assert calls==[(sys.executable,[sys.executable,str(ROOT/'benchmarks/misty_idle_budget/adapter.py'),*args])]
    with patch.object(sys,'argv',[adapter.__file__,'--native-exchange']):
        try:adapter.main()
        except ValueError:pass
        else:raise AssertionError('Incomplete parent flags accepted')
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    from benchmarks.misty_native_exchange.policy import Controller
    delegated=[]
    def check_route():
        assert base.Controller.func is Controller
        assert base.Controller.keywords == {'native_exchange': True, 'exchange_library': library}
        assert sys.argv == [parent.__file__, *[v for v in args if v != '--idle-belief-budget']]
        delegated.append(True)
    with patch.object(base,'Controller',base.Controller),patch.object(parent,'main',check_route), \
            patch.object(sys,'argv',[adapter.__file__,'--native-exchange','--exchange-library',library,*args]):
        adapter.main()
    assert delegated == [True]
    return dict(passed=True,defaultOffExec=True,requiresFrozenParent=True,enabledRoute=True)


def decision(plan,arm,seed,index,out):
    manifest=read(ROOT/plan['manifest'])
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(manifest['stockfish'],enabled=True)
    import chess
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_idle_budget.policy import Controller as Parent,IdleBudgetEnumerator
    from benchmarks.misty_native_exchange.policy import Controller
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    original={name:getattr(engine_v2.EngineV2,name) for name in ('_commit_material_check','_catastrophe_prune')}
    case=None if index is None else plan['cases'][index]
    feature=read(ROOT/(plan['parityCase'] if case is None else case['feature']))
    side=False if case is None else feature['color']=='white'
    c=Parent(side,seed) if arm=='parent' else Controller(side,seed,native_exchange=arm=='native',exchange_library=str(ROOT/plan['library']) if arm=='native' else None)
    engine=c.strategy._engine
    assert all(getattr(engine_v2.EngineV2,n) is f for n,f in original.items())
    assert all((name in vars(engine)) == (arm=='native') for name in original)
    try:
        if case is None:
            for event in feature['events'][:4]:
                if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                c.accept([event['observation']])
            c.enum.advance(time.monotonic()+10.)
            assert c.enum.native.finished() and c.enum.size>32
            clock,inc,iterations=180.,2.,8
        else:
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
            engine.enumerator=c.enum;c.enum.advance(time.monotonic()+.1)
            assert c.enum.native.finished() and c.enum.size==len(feature['roots'])
            clock,inc,iterations=case['clock'],2.,None
        before=dict(snapshot=c.enum.snapshot.__dict__,rng=repr(engine.rng.getstate()),observation=c.history.current)
        with patch.object(Path,'read_text',portable_read):move,row=c.play([],clock,inc,iterations)
        save(out/'decision.json',row)
        audit_decision(row,c.history.current,'white' if side else 'black');audit_idle(row)
        assert row['source'] in ('search','search_checkpoint') and move in c.history.legal_moves()
        assert row['budgetSeconds']==runtime.budget(clock,inc) and row['decisionSeconds']<=row['budgetSeconds']+.1
        assert row['snapshot']==before['snapshot'] and c.enum.rescue_end is None
        assert all(getattr(engine_v2.EngineV2,n) is f for n,f in original.items())
        assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
        assert row['uci']['hardKills']==0 and row['treeNodes']<=8192
        assert len(row['roots'])<=32 and row['kingGuard']['completed']
        assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
        if arm=='native':
            assert row['nativeExchange']['enabled'] and row['nativeExchange']['errors']==0
            assert row['nativeExchange']['librarySha256']==plan['librarySha256']
        else:assert 'nativeExchange' not in row
        solution=engine.last_solution
        policy={m.uci():p for m,p in solution.strategy_at_root.items()}
        assert policy and all(math.isfinite(p) and p>=0 for p in policy.values())
        assert abs(sum(policy.values())-1.)<1e-6
        if case is None:
            assert row['iterations']==8 and not row['searchInterrupted']
            assert all(g['completed'] for g in row['guards'])
        fingerprint=dict(move=row['move'],roots=row['roots'],policy=policy,iterations=row['iterations'],
            treeNodes=row['treeNodes'],rng=repr(engine.rng.getstate()),riskCounts=row['kingGuard']['counts'],
            riskValues=row['kingGuard']['values'],endpoint=row['endpoint'],digest=row['digest'])
        return dict(passed=True,arm=arm,seed=seed,case=case['id'] if case else 'fixed-work-parity',
            before=before,fingerprint=fingerprint,seconds=row['decisionSeconds'],budgetSeconds=row['budgetSeconds'],
            guards=row['guards'],relativeEndpointOnly=case is not None,strengthEvidence=False)
    finally:c.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','decision'));p.add_argument('--arm',choices=('parent','off','native'))
    p.add_argument('--seed',type=int);p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.mode:
        r=contracts(plan) if a.mode=='contracts' else decision(plan,a.arm,a.seed,a.index,a.output)
        save(a.output/'result.json',r);return
    with locked_job(a.plan) as job:
        for prerequisite in plan['prerequisites']:assert read(ROOT/prerequisite)['passed']
        def run(label,mode,*extra):
            folder=job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--mode',mode,'--output',folder,*extra],plan['processSeconds'])
            return read(folder/'result.json')
        run('contracts','contracts');parity=[];decisions=[]
        for seed in plan['paritySeeds']:
            group=[run(f'parity-{seed}-{arm}','decision','--arm',arm,'--seed',seed) for arm in ('parent','off','native')]
            assert group[0]['fingerprint']==group[1]['fingerprint']==group[2]['fingerprint']
            assert group[0]['before']==group[1]['before']==group[2]['before']
            parity.extend(group)
        for i,case in enumerate(plan['cases']):
            group=[run(f'decision-{i}-{arm}','decision','--arm',arm,'--seed',case['seed'],'--index',i) for arm in (('parent','native') if i%2==0 else ('native','parent'))]
            assert group[0]['before']==group[1]['before']
            assert group[0]['fingerprint']['roots']==group[1]['fingerprint']['roots']
            decisions.extend(group)
        save(job.out/'gate.json',dict(passed=True,processes=len(job.state['attempts']),
            defaultOffAndFullCompletionParitySeeds=len(plan['paritySeeds']),privateContexts=len(plan['cases']),
            decisions=decisions,parity=parity,newGames=0,strengthEvidence=False,
            limitations='Fixed-work parity and full-turn deadline contracts on four previously used development '
            'contexts re-rooted from authentic private retained pools; not held-out strength evidence or a full-game rollout.'))


if __name__=='__main__':main()
