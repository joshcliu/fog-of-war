"""Measure paired cold child queries; a fresh interpreter owns each engine stream."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]


def run(package, path, mode, output):
    sys.path[:0]=[str(package),str(package/'correctness/native'),str(package/'correctness/source/src'),
                  str(package/'runtime/site-packages'),str(package/'vendor/mit-starter'),str(ROOT)]
    import chess
    import thp_policy
    import fow_bounded as bounded
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_resolve_throughout.configuration import configure

    assert Path(bounded.__file__).resolve().is_relative_to(package)
    thp_policy.configure(allow_unsupported=True)
    configure(package/'runtime/stockfish',enabled=True)
    active=mode=='selective'
    case=json.loads(path.read_text())
    rows=[]
    with startup_slot(output.parent/'slots',1,output.with_suffix('.startup.jsonl'),output.stem):
        evaluator=StockfishLeafEval(path=str(package/'runtime/stockfish'),use_lean=True)
    try:
        def compute(board, pov):
            if active:
                return evaluator.evaluate_children(board,pov,selective=True)
            return evaluator.evaluate_children(board,pov)

        for entry in case['boards']:
            board=chess.Board(entry['fen'])
            legal=sorted(board.legal_moves,key=lambda m:m.uci())
            pov=entry['perspective']=='white'
            assert board.is_valid() and legal
            before=evaluator.children_cache_misses
            started=time.perf_counter()
            scores=compute(board,pov)
            complete={m:scores[m] if m in scores else bounded.fast_material_child(board,m,pov) for m in legal}
            cold=time.perf_counter()-started
            assert evaluator.children_cache_misses==before+1 and scores.keys() <= set(legal)
            assert all(math.isfinite(v) and abs(v)<=1 for v in complete.values())
            mover_sign=1 if pov==board.turn else -1
            mover_values={m.uci():mover_sign*v for m,v in complete.items()}
            cheap={m.uci():mover_sign*bounded.fast_material_child(board,m,pov) for m in legal}
            chosen=min(mover_values,key=lambda m:(-mover_values[m],m))
            # Cache and synthetic fault checks run after the timed sequence, so
            # test queries never warm the hash for the next measured position.
            rows.append(dict(fen=entry['fen'],moverValues=mover_values,rawMoves=sorted(m.uci() for m in scores),
                             cheap=cheap,chosen=chosen,coldSeconds=cold))
        if active:
            assert evaluator.selective_short==0, 'incomplete or no-PV ranked request'
            for entry, row in zip(case['boards'],rows):
                board=chess.Board(entry['fen'])
                pov=entry['perspective']=='white'
                hits=evaluator.children_cache_hits
                cached=compute(board,pov)
                assert evaluator.children_cache_hits==hits+1
                if len(row['moverValues'])>2:
                    misses=evaluator.children_cache_misses
                    full=evaluator.evaluate_children(board,pov)
                    assert evaluator.children_cache_misses==misses+1
                    assert compute(board,pov) is full
            # A truncated PV has no valid boundary. The next full request
            # must hit the engine and never pick up that incomplete entry.
            board=chess.Board()
            evaluator._children_cache.clear()
            child=evaluator._engine.children_eval
            evaluator._engine.children_eval=lambda fen, n: {'e2e4':('cp',12)}
            try:
                missing=evaluator.selective_short
                short=compute(board,True)
                assert set(short)=={chess.Move.from_uci('e2e4')} and evaluator.selective_short==missing+1
                assert not evaluator._children_cache
            finally:
                evaluator._engine.children_eval=child
        assert evaluator.restart_count==0 and evaluator._engine.p.stdout.hard_kills==0
        report=dict(caseHash=hashlib.sha256(path.read_bytes()).hexdigest(),mode=mode,rows=rows,
            coldSeconds=sum(r['coldSeconds'] for r in rows),cacheAndFaultChecks=active,
            queries=getattr(evaluator,'selective_queries',0),filled=getattr(evaluator,'selective_filled',0))
        with output.open('x') as f:json.dump(report,f,allow_nan=False);f.write('\n')
    finally:evaluator.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('package',type=Path);p.add_argument('case',type=Path)
    p.add_argument('mode',choices=['control','off','selective']);p.add_argument('output',type=Path)
    args=p.parse_args();run(args.package.resolve(),args.case,args.mode,args.output)
