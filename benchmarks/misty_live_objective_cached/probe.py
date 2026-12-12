"""Development-only fixed-work parity; live games use the full controller."""
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]


def run(plan,arm,index,out):
    from benchmarks.sketch5_parallel import save
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    feature=json.loads((ROOT/plan['probeCases']).read_text())['cases'][index]
    seed=plan['probeSeedStart']+index
    manifest=json.loads((ROOT/plan['manifest']).read_text());results=[]
    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        import chess
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_live_objective_cached.observe import observe
        from referee import FowBoard,observation,fow_moves
        side=feature['color']=='white';c=Controller(side,seed)
        try:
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
            engine=c.strategy._engine;engine.enumerator=c.enum;c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size==len(set(feature['roots']))
            before=dict(snapshot=dict(c.enum.snapshot.__dict__),rng=repr(engine.rng.getstate()))
            with observe(arm=='observer',verify_reference=arm=='observer',
                         benchmark_reads=128 if arm=='observer' else 0) as trace:
                move,row=c.play([],180.,2.,fixed_iterations=64)
            save(out/'decision.json',row);audit_decision(row,c.history.current,feature['color']);audit_idle(row)
            assert row['source']=='search' and row['error'] is None and not row['searchInterrupted']
            assert row['iterations']==64 and not row['guardIncomplete'] and row['kingGuard']['completed']
            assert row['decisionSeconds']<=row['budgetSeconds']+.1 and row['snapshot']==before['snapshot']
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==row['uci']['hardKills']==0
            assert move.uci() in legal
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy={m.uci():p for m,p in engine.last_solution.strategy_at_root.items()},
                rng=repr(engine.rng.getstate()),values=row['kingGuard']['values'],risk=row['kingGuard']['counts'])
            if arm=='observer':
                assert trace['first']['iterations']==1 and trace['last']['iterations']==64
                assert trace['readouts']==4 # checkpoints at1/32/64 plus normal final readout
                assert trace['referenceMatches']==4 and trace['benchmark']['actionUnaffected']
            else:assert trace['readouts']==0
            results.append(dict(passed=True,before=before,fingerprint=fingerprint,trace=trace,
                case=feature['id'],seed=seed,developmentParityOnly=True,newGames=0))
        finally:c.close()
    idle_adapter.main=play
    runtime=out/'runtime.json';save(runtime,dict(arms=dict(combined=dict(build=plan['candidateBuild'],combined=True))))
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    sys.argv=[adapter.__file__,'--correctness-plan',str(runtime),'--correctness-arm','combined',
        *plan['baseFlags'],'--seed',str(seed),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(results)==1;save(out/'result.json',results[0])
