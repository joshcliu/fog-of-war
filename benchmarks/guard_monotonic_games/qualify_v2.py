"""Remote edge contracts and fixed-work private full-turn comparisons."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace, MethodType

ROOT=Path(__file__).resolve().parents[2]


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as stream:
        json.dump(value,stream,indent=2);stream.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--index',type=int)
    ap.add_argument('--arm',choices=['parent','off','on'],default='on');a=ap.parse_args()
    plan=json.loads(a.plan.read_text());payload=ROOT/plan['opponent']['root']
    sys.path[:0]=[str(payload/'correctness/native'),str(payload/'correctness/source/src'),str(payload),
                 str(payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import chess
    from fow_chess import engine_v2
    import fow_bounded as runtime
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    if a.index is None:
        from fow_chess.engine_profile import PROFILES
        from benchmarks.misty_lazy_material.probe import RecordedPool
        from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit
        from benchmarks.guard_monotonic.patch import make_guard
        from benchmarks.guard_monotonic_games.audit import contracts
        from benchmarks.continual_search.startup_admission import contracts as startup_contracts
        from referee import FowBoard,fow_moves
        PROFILES['v1.6'].apply_process_flags()
        functions=dict(parent=make_shortcircuit(engine_v2),off=make_guard(engine_v2),on=make_guard(engine_v2,enabled=True))
        fixtures=[dict(name='immediate royal capture',fen='7k/8/8/8/8/8/8/Kr5R w - - 0 1',
                       move='h1h8',values={'h1h8':1.,'a1b1':0.}),
                  dict(name='unsupported alternative',fen=chess.STARTING_FEN,
                       move='a2a3',values={'a2a3':0.,'a3a8':1.}),
                  dict(name='empty component sample',fen=None,move='a2a3',values={'a2a3':0.})]
        rows=[]
        for fixture in fixtures:
            result={}
            for arm,fn in functions.items():
                engine=SimpleNamespace(enumerator=RecordedPool([fixture['fen']] if fixture['fen'] else []),
                    perspective=True,rng=random.Random(plan['qualificationSeed']),_hv_prune_adaptive=None,
                    _hv_prune_tau=None,_hv_prune_pref=None,_hv_prune_pmax=None,_hv_prune_king_floor=None)
                move=chess.Move.from_uci(fixture['move'])
                with runtime.Turn(float('inf'),float('inf'),0,'edge',phase='commit') as turn:
                    output=fn(engine,move,{chess.Move.from_uci(m):v for m,v in fixture['values'].items()},.12,{move:1.})
                assert turn.guards[0]['completed'] and output==move
                if fixture['fen']:
                    board=FowBoard(fixture['fen']);assert output in fow_moves(board)
                    board.push(output)
                    if fixture['name']=='immediate royal capture':assert board.king(False) is None
                result[arm]=dict(move=output.uci(),rng=repr(engine.rng.getstate()),samples=engine.enumerator.samples)
            assert result['parent']==result['off']
            rows.append(dict(name=fixture['name'],arms=result))
        result=contracts();result.update(edges=rows,startup=startup_contracts(a.output/'startup-contracts'))
        save(a.output/'result.json',result);return
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent
    from benchmarks.guard_monotonic_games.controller import Controller
    from benchmarks.public_prior.features import prefix
    from benchmarks.continual_search.startup_admission import startup_slot
    case=plan['cases'][a.index]
    replay=ROOT/case['replay'];assert hashlib.sha256(replay.read_bytes()).hexdigest()==case['sha256']
    private=prefix(json.loads(replay.read_text()),case['side'],case['ply'])
    save(a.output/'private.json',private)
    controller=None
    try:
        with startup_slot(ROOT/plan['output']/'startup-slots',2,a.output/'startup.jsonl',a.arm,300):
            controller=(Parent(case['side']=='white',case['seed'],catastrophe_shortcircuit=True) if a.arm=='parent'
                        else Controller(case['side']=='white',case['seed'],enabled=a.arm=='on'))
        end=time.monotonic()+120
        for ply,view in enumerate(private['observations']):
            if str(ply-1) in private['ownMoves']:controller.own=chess.Move.from_uci(private['ownMoves'][str(ply-1)])
            controller.accept([view]);controller.enum.advance(end)
            assert controller.enum.native.finished(),'Private restoration exceeded allowance'
        assert controller.history.current==private['features']['view'] and controller.own is None
        assert controller.enum.size>0
        assert sorted(m.uci() for m in controller.history.legal_moves())==private['features']['legal']
        # Raw-search reproducibility is a fixed-work diagnostic, not a test of
        # wall-clock scheduling. All arms bypass both optional Python material
        # guards here; the same unchanged functions are exercised in the edge
        # contracts, 223-context component diagnostic and subsequent timed games.
        engine=controller.strategy._engine
        installed=str(engine._catastrophe_prune.__func__.__wrapped__.__code__.co_filename)
        def retain_input(engine,move,*args,**kwargs):return move
        engine._commit_material_check=MethodType(retain_input,engine)
        engine._catastrophe_prune=MethodType(retain_input,engine)
        move,row=controller.play([],180.,2.,fixed_iterations=plan['qualificationIterations'])
        save(a.output/'observed-turn.json',dict(move=move.uci(),row=row,installedPrune=installed,
            diagnosticMaterialGuardsBypassed=True))
        assert row['source']=='search' and move in controller.history.legal_moves()
        assert row['iterations']==plan['qualificationIterations'] and not row['searchInterrupted']
        assert not row['error'] and row['uci']['hardKills']==row['uci']['restarts']==0
        assert row['decisionSeconds']<=row['budgetSeconds']+.15
        assert not row['guards']
        solution=controller.strategy._engine.last_solution
        raw=dict(roots=row['roots'],policy={m.uci():p for m,p in solution.strategy_at_root.items()},
            value=solution.value_at_root,values={m.uci():v for m,v in solution.action_values_at_root.items()},
            iterations=solution.iterations,treeNodes=row['treeNodes'],digest=row['digest'])
        fixed=dict(move=move.uci(),raw=raw,rng=repr(controller.strategy._engine.rng.getstate()))
        save(a.output/'result.json',dict(passed=True,arm=a.arm,fixed=fixed,row=row,
            strengthEvidence=False,diagnosticMaterialGuardsBypassed=True,installedPrune=installed,restoreOffClock=True,privateRecordedClock=private['features']['clock']))
    finally:
        if controller is not None:controller.close()


if __name__=='__main__':main()
