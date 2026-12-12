"""Component replay and synthetic invariants; no bot, search or evaluator runs."""
import argparse
import json
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def save(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False); f.write('\n')


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--index',type=int); ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args(); plan=json.loads(args.plan.read_text()); payload=ROOT/plan['payload']
    sys.path[:0]=[str(payload/'correctness/native'),str(payload/'correctness/source/src'),
        str(payload),str(payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr import gt_cfr,leaf_eval
    from benchmarks.misty_lazy_material.probe import RecordedPool
    from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit
    from benchmarks.guard_monotonic.patch import make_guard
    PROFILES['v1.6'].apply_process_flags()
    functions={'parent':make_shortcircuit(engine_v2),'off':make_guard(engine_v2),
               'on':make_guard(engine_v2,enabled=True)}
    original=engine_v2.EngineV2._catastrophe_prune
    real_check=runtime.guard_check

    def invoke(case,arm,*,mixed=False,adaptive=None,interrupt=None):
        pool=RecordedPool(case['roots'])
        engine=SimpleNamespace(enumerator=pool,perspective=case['side']=='white',
            rng=random.Random(plan['seed']),_hv_prune_adaptive=adaptive,
            _hv_prune_tau=None,_hv_prune_pref=None,_hv_prune_pmax=None,_hv_prune_king_floor=None)
        move=chess.Move.from_uci(case['move'])
        values={chess.Move.from_uci(m):v for m,v in case['values'].items()}
        strategy={m:(i+1)/sum(range(1,len(values)+1)) for i,m in enumerate(values)} if mixed else {move:1.}
        before=engine.rng.getstate(); checks=0
        def check():
            nonlocal checks
            checks+=1
            if interrupt is not None and checks>=interrupt:
                engine.rng.random()
                raise runtime.BudgetExpired('injected monotonic diagnostic cancellation')
            real_check()
        begin=time.monotonic()
        with patch.object(runtime,'guard_check',check),runtime.Turn(float('inf'),float('inf'),0,'diagnostic',phase='commit') as turn:
            result=functions[arm](engine,move,values,.12 if adaptive is False else float(os.environ.get('FOW_HV_PRUNE_FRAC','0')),strategy)
        assert runtime.CURRENT is None and len(turn.guards)==1 and not turn.guard_active
        assert result.uci() in case['legal']
        if not turn.guards[0]['completed']:
            assert result==move and engine.rng.getstate()==before
        assert engine_v2.EngineV2._catastrophe_prune is original
        return dict(move=result.uci(),completed=turn.guards[0]['completed'],
            rng=repr(engine.rng.getstate()),samples=pool.samples,seconds=time.monotonic()-begin,
            checks=checks)

    if args.index is None:
        moves=['a2a3','b2b3','c2c3']; fens=[]
        for i in range(4):
            b=chess.Board();b.fullmove_number=i+1;fens.append(b.fen())
        rng=random.Random(plan['contractSeed']); tables=[]
        tables.append(dict(kings=[set(),set(range(4)),set()],material=[{0},set(),set(range(4))],
                           values=[0.,-1.,-.5],fatal=True))
        for _ in range(256):
            kings=[];material=[]
            for m in moves:
                ks={i for i in range(4) if rng.random()<.35};kings.append(ks)
                material.append({i for i in range(4) if i not in ks and rng.random()<.5})
            tables.append(dict(kings=kings,material=material,values=[rng.uniform(-1.,1.)for m in moves],fatal=False))
        results=[];violations=0;fixed=0
        for index,table in enumerate(tables):
            def king(board,side):
                m=moves.index(board.peek().uci());return -1. if board.fullmove_number-1 in table['kings'][m] else None
            def material(board,side,cp):
                m=moves.index(board.peek().uci());return 2000. if board.fullmove_number-1 in table['material'][m] else 0.
            case=dict(side='white',roots=fens,move=moves[0],values=dict(zip(moves,table['values'])),legal=moves)
            with patch.object(leaf_eval,'king_capture_imminent',king),patch.object(gt_cfr,'_max_opponent_material_gain',material):
                for adaptive in (False,True):
                    for mixed in (False,True):
                        r={arm:invoke(case,arm,adaptive=adaptive,mixed=mixed) for arm in functions}
                        assert all(x['completed'] for x in r.values())
                        for key in ('move','rng','samples'):assert r['parent'][key]==r['off'][key]
                        risks={arm:len(table['kings'][moves.index(x['move'])]) for arm,x in r.items()}
                        assert risks['on']<=len(table['kings'][0])
                        bad=risks['parent']>len(table['kings'][0]);violations+=bad;fixed+=bad and risks['on']<risks['parent']
                        if table['fatal']:assert r['parent']['move']==moves[1] and r['on']['move']==moves[0]
                        results.append(dict(table=index,adaptive=adaptive,mixed=mixed,risks=risks,
                            inputRisk=len(table['kings'][0]),moves={a:x['move']for a,x in r.items()}))
                if index<2:
                    for arm in functions:
                        for at in (1,3):assert not invoke(case,arm,interrupt=at)['completed']
        assert violations>=4 and fixed==violations
        save(args.output/'result.json',dict(passed=True,syntheticTables=len(tables),comparisons=len(results),
            parentViolations=violations,correctedViolations=0,fixed=fixed,rows=results,
            defaultOffParity=True,cancellationRestoresRng=True,strengthEvidence=False))
        return

    inputs=json.loads((ROOT/plan['inputs']).read_text());case=inputs['cases'][args.index]
    from referee import FowBoard,fow_moves,observation
    side=case['side']=='white'
    for fen in case['roots']:
        b=FowBoard(fen);assert b.turn==side and observation(b,side)==case['view']
        assert set(case['values'])<={m.uci()for m in fow_moves(b)}
    def risk(move):
        hits=used=0
        for fen in case['roots']:
            b=chess.Board(fen);m=chess.Move.from_uci(move)
            if m not in b.pseudo_legal_moves and m not in b.legal_moves:continue
            used+=1;b.push(m);target=b.king(side)
            # Independent Fog-of-War move generator, not the function under test.
            if target is not None and any(q.to_square==target for q in fow_moves(FowBoard(b.fen()))):hits+=1
        return dict(hits=hits,used=used,fraction=hits/used if used else 1.)
    initial=risk(case['move']);rows=[]
    for mixed in (False,True):
        group={arm:invoke(case,arm,mixed=mixed) for arm in functions}
        assert all(r['completed']for r in group.values())
        for key in ('move','rng','samples'):assert group['parent'][key]==group['off'][key]
        risks={arm:risk(r['move']) for arm,r in group.items()}
        assert risks['on']['fraction']<=initial['fraction']+1e-12
        rows.append(dict(mixed=mixed,arms=group,risks=risks))
    cancellation=[]
    for arm in functions:
        for at in (1,3):
            r=invoke(case,arm,interrupt=at);assert not r['completed']
            cancellation.append(dict(arm=arm,at=at,passed=True))
    save(args.output/'result.json',dict(passed=True,id=case['id'],inputRisk=initial,
        rows=rows,cancellation=cancellation,privateRoots=len(case['roots']),
        actualLivePruneReproduction=False,strengthEvidence=False))


if __name__=='__main__':main()
