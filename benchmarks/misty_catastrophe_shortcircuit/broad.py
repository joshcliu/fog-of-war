"""Broader private-support and unsafe-action parity for the unchanged shortcut."""
import argparse
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_lazy_material.probe import RecordedPool
from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit


def read(p):return json.loads(Path(p).read_text())


def check(plan,out):
    import chess
    from referee import FowBoard,fow_moves,observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'],enabled=True)
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.engine_profile import PROFILES
    PROFILES['v1.6'].apply_process_flags()
    parent=engine_v2.EngineV2._catastrophe_prune; candidate=make_shortcircuit(engine_v2)
    cases=[]
    for filename in plan['privateCases']:
        d=read(ROOT/filename)
        for fen in d['selectedFens']:
            board=FowBoard(fen)
            assert board.turn==d['side'] and observation(board,d['side'])==d['observation']
        eligible={m:r['fraction'] for m,r in d['risk'].items() if r['fraction'] is not None}
        least=min(eligible,key=lambda m:(eligible[m],m))
        most=min(eligible,key=lambda m:(-eligible[m],m))
        for move in dict.fromkeys([d['chosen'],least,most]):
            cases.append(dict(id=Path(filename).stem+':'+move,side=d['side'],roots=d['selectedFens'],
                legal=d['legalMoves'],move=move,synthetic=False,original=move==d['chosen'],
                risk=eligible[move],privateSource=filename))
    # Synthetic semantic fixtures are not historical strength cases.
    for index,item in enumerate(plan['synthetic']):
        for mirrored in (False,True):
            board=FowBoard(item['fen']);move=chess.Move.from_uci(item['move'])
            if mirrored:
                board=FowBoard(board.mirror().fen(en_passant='xfen'))
                move=chess.Move(chess.square_mirror(move.from_square),chess.square_mirror(move.to_square),move.promotion)
            legal=sorted(m.uci() for m in fow_moves(board));assert move.uci() in legal
            cases.append(dict(id=f'synthetic-{index}-{mirrored}',side=board.turn,roots=[board.fen(en_passant='xfen')],
                legal=legal,move=move.uci(),synthetic=True,original=True))
    save(out/'cases.json',cases)
    def invoke(case,fn,adaptive,index):
        pool=RecordedPool(case['roots']);engine=SimpleNamespace(enumerator=pool,perspective=case['side'],
            rng=random.Random(plan['seed']+index),_hv_prune_adaptive=adaptive,_hv_prune_tau=None,
            _hv_prune_pref=None,_hv_prune_pmax=None,_hv_prune_king_floor=None)
        moves=[chess.Move.from_uci(m) for m in sorted(case['legal'])]
        values={m:.08*(i/max(1,len(moves)-1)-.5) for i,m in enumerate(moves)}
        strategy={m:(i+1)/sum(range(1,len(moves)+1)) for i,m in enumerate(moves)}
        start=time.monotonic()
        with runtime.Turn(float('inf'),float('inf'),0,'broad-private-input',phase='commit') as turn:
            move=fn(engine,chess.Move.from_uci(case['move']),values,.12,strategy)
        elapsed=time.monotonic()-start
        assert runtime.CURRENT is None and len(turn.guards)==1 and turn.guards[0]['completed']
        assert move.uci() in case['legal']
        assert elapsed<=plan['maximumCallSeconds'],case['id']
        return dict(move=move.uci(),seconds=elapsed,rng=repr(engine.rng.getstate()),samples=pool.samples)
    rows=[]
    for index,case in enumerate(cases):
        for adaptive in (True,False) if case['original'] else (True,):
            order=(False,True) if index%2==0 else (True,False)
            pair={arm:invoke(case,candidate if arm else parent,adaptive,index) for arm in order}
            assert all(pair[False][k]==pair[True][k] for k in ('move','rng','samples')),(case['id'],adaptive)
            rows.append(dict(id=case['id'],synthetic=case['synthetic'],adaptive=adaptive,
                worlds=len(case['roots']),input=case['move'],output=pair[False]['move'],
                changed=pair[False]['move']!=case['move'],parentSeconds=pair[False]['seconds'],
                candidateSeconds=pair[True]['seconds']))
            save(out/'comparisons.json',rows)
    assert engine_v2.EngineV2._catastrophe_prune is parent
    redirecting=sum(r['changed'] for r in rows)
    large_sources={c['privateSource'] for c in cases if not c['synthetic'] and len(c['roots'])==1000}
    synthetic_changes=sum(r['changed'] for r in rows if r['synthetic'])
    return dict(passed=redirecting>=4 and synthetic_changes>=2 and len(large_sources)>=2,
        integrityPassed=True,privateSources=len(plan['privateCases']),largeSources=len(large_sources),
        comparisons=len(rows),redirectingComparisons=redirecting,syntheticRedirects=synthetic_changes,
        maximumParentSeconds=max(r['parentSeconds'] for r in rows),
        maximumCandidateSeconds=max(r['candidateSeconds'] for r in rows),
        strengthEvidence=False,newGames=0,automaticGameLaunch=False,limitations=plan['limitations'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--child',action='store_true')
    a=p.parse_args();plan=read(a.plan);out=ROOT/plan['output']
    if a.child:save(out/'gate.json',check(plan,out));return
    with locked_job(a.plan) as job:
        job.run('broad-parity',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--child'],plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__=='__main__':main()
