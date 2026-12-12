"""Exercise the bounded root-initialization candidate on private histories."""
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]

def run(package,case_path,mode):
    sys.path[:0]=[str(package),str(package/'correctness/native'),str(package/'correctness/source/src'),
                 str(package/'runtime/site-packages'),str(package/'vendor/mit-starter'),str(ROOT)]
    import chess
    import fow_bounded as b
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    from benchmarks.continual_search.startup_admission import startup_slot
    configure(package/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    case=json.loads(case_path.read_text())
    assert set(case)=={'observations','ownMoves','side','ply','clock','seed'}
    with startup_slot(os.environ['RESEARCH_MEMORY_STARTUP_SLOTS'],1,
                      os.environ['RESEARCH_MEMORY_STARTUP_LOG'],mode):
        controller=policy.Controller(case['side']=='white',case['seed'],catastrophe_shortcircuit=True)
    if mode in ('off','material_off'):b.ENABLE_FAST_MATERIAL=False
    if mode not in ('timed','critical'):
        b.refinement_iterations=lambda _:range(64)
        b.refinement_stop=lambda:False
    evaluator=controller.strategy._engine._stockfish
    original_eval=evaluator.evaluate_children
    injected=0
    def evaluate(*args,**kwargs):
        nonlocal injected
        turn=b.CURRENT
        if mode in ('seed_deadline','seed_material','material_off','material_on') and getattr(turn,'bootstrap_operation_deadline',None) is not None:
            injected+=1
            if mode=='seed_deadline':
                turn.bootstrap_operation_deadline=turn.bootstrap_evaluation_end=time.monotonic()-1e-6
                b.check()
            turn.bootstrap_evaluation_end=time.monotonic()-1e-6
            return {}
        if mode=='deadline' and turn is not None and turn.solution is not None:
            injected+=1
            raise b.BudgetExpired('injected post-checkpoint evaluator deadline')
        return original_eval(*args,**kwargs)
    evaluator.evaluate_children=evaluate
    original_value=evaluator.evaluate
    def value(*args,**kwargs):
        nonlocal injected
        turn=b.CURRENT
        if mode in ('bp_deadline','bp_material') and getattr(turn,'bootstrap_operation_deadline',None) is not None:
            injected+=1
            turn.bootstrap_evaluation_end=time.monotonic()-1e-6
            if mode=='bp_deadline':
                turn.bootstrap_operation_deadline=turn.bootstrap_evaluation_end
                b.check()
            return b.bootstrap_material_value(*args,**kwargs)
        return original_value(*args,**kwargs)
    evaluator.evaluate=value
    if mode in ('rss','virtual','unreadable','critical'):
        original_snapshot=b._memory_snapshot
        def snapshot():
            nonlocal injected
            if b.CURRENT is not None and b.CURRENT.solution is not None:
                injected+=1
                if mode=='unreadable':raise OSError('injected unavailable memory reading')
                rss,vms=original_snapshot()
                if mode=='critical':rss=b.MEMORY_RSS_LIMIT
                if mode=='rss':rss=b.MEMORY_RSS_LIMIT-b.MEMORY_RSS_RESERVE
                if mode=='virtual':vms=b.MEMORY_VIRTUAL_LIMIT-b.MEMORY_VIRTUAL_RESERVE
                return rss,vms
            return original_snapshot()
        b._memory_snapshot=snapshot
    try:
        expiry=time.monotonic()+120
        for ply,view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:controller.own=chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            controller.accept([view]);controller.enum.advance(expiry)
            assert controller.enum.native.finished(),('reconstruction deadline',ply)
        legal=sorted(m.uci() for m in controller.history.legal_moves())
        move,row=controller.play([],30. if mode=='timed' else case['clock'],.5 if mode=='timed' else 2.)
        assert move.uci()==row['move'] and move.uci() in legal
        assert row['decisionSeconds']<=row['budgetSeconds']+.05 and row['error'] is None
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        assert row['source'] in ('search','search_checkpoint') and row['iterations']>0
        assert row['kingGuard']['completed'] and row['kingGuard']['output']==row['move']
        info=row['anytimeSearch']
        assert info['checkedMove']==row['move'] and info['checkedEndpoint']==row['endpoint']
        assert info['checkedDigest']==row['digest'] and info['checkedIterations']>0
        assert len(set(row['roots']))==len(row['roots'])==min(128,row['currentWorlds'])
        if mode not in ('original','off'):
            boot=row['boundedBootstrap']
            assert boot['enabled'] and boot['roots']==len(row['roots'])
            assert boot['remainingFraction']==.5
            if mode.startswith('seed_') or mode.startswith('material_'):
                assert injected>0 and boot['material']==len(row['roots'])
                assert boot['cancelled']==int(mode=='seed_deadline')
            if mode in ('bp_deadline','bp_material'):
                assert injected==1
                assert row['bootstrapBlueprint']['material']>0
                assert row['bootstrapBlueprint']['cancelled']==int(mode=='bp_deadline')
            if mode in ('rss','virtual','unreadable'):
                expected={'rss':'rss_headroom','virtual':'virtual_headroom','unreadable':'measurement_unavailable'}[mode]
                assert injected>0 and row['memoryGrowth']['freezeReason']==expected and row['iterations']==64
            if mode=='critical':assert injected>0 and row['memoryGrowth']['stopReason']=='memory_publication'
            if mode=='deadline':assert injected==1 and row['searchInterrupted']
        return dict(passed=True,mode=mode,case=str(case_path.relative_to(ROOT)),injected=injected,turn=row)
    finally:controller.close()

if __name__=='__main__':
    package,case,mode,output=sys.argv[1:]
    result=run(Path(package).resolve(),Path(case).resolve(),mode)
    with Path(output).open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
