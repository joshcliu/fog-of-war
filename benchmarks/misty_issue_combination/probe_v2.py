"""Exact adapter routing, private-history expansion and deadline diagnostics."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_issue_combination.stop_probe import StopTrace as Trace


def read(path): return json.loads(Path(path).read_text())


def policy_fingerprint(engine):
    sol = engine.last_solution
    assert sol is not None
    policy = {m.uci():p for m,p in sol.strategy_at_root.items()}
    assert policy and all(math.isfinite(p) and p>=0 for p in policy.values())
    assert abs(sum(policy.values())-1.) < 1e-6
    return dict(policy=policy, values={m.uci():v for m,v in sol.action_values_at_root.items()},
        iterations=sol.iterations, treeNodes=sol.total_tree_nodes,
        roots=list(engine.last_root_fens), rng=repr(engine.rng.getstate()))


def run(plan, arm, stage, index, output):
    mode = 'parent' if arm=='parent' else 'candidate'
    build = ROOT/plan['build']/mode
    spec = plan['fixedCases' if stage in ('fixed','interrupt') else 'controllerCases'][index]
    manifest = read(ROOT/plan['manifest'])
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done=[]

    def decision():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_bridge.adapter import decode
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from referee import FowBoard,observation,fow_moves
        side=spec['side']=='white'
        controller=Controller(side,spec['seed'])
        engine=controller.strategy._engine
        assert (engine._expansion_budget,engine._kluss_soft)==((100,True) if arm=='on' else (2000,None))
        assert bool(getattr(runtime,'ISSUE5_CONTROLLED_GROWTH',False))==(arm=='on')
        trace=Trace(runtime,force=stage=='interrupt')
        try:
            if stage in ('fixed','interrupt'):
                case=read(ROOT/spec['path'])
                assert set(case)=={'side','endpoint','events'} and case['side']==spec['side']
                for ply,event in enumerate(case['events']):
                    assert set(event)<={'kind','observation','ownMove'}
                    assert event['kind']==('initial' if ply==0 else 'own' if ply%2 else 'opponent')
                    assert len(event['observation'])==64 and not set(event['observation'])-set('?-PNBRQKpnbrqk')
                    if event['kind']=='own':controller.own=chess.Move.from_uci(event['ownMove'])
                    controller.accept([event['observation']])
                controller.enum.advance(time.monotonic()+plan['beliefFixtureSeconds'])
                assert controller.enum.native.finished() and 0<controller.enum.size<=32
                assert controller.enum.snapshot.coverage=='exact'
                legal=controller.history.legal_moves();_,pieces=decode(controller.history.current)
                before=dict(snapshot=vars(controller.enum.snapshot).copy(),rng=repr(engine.rng.getstate()))
                start=time.monotonic();trace.install()
                with runtime.Turn(start+60.,start+50.,len(controller.enum.events),controller.enum.digest) as turn:
                    turn.legal_moves=tuple(legal);turn.enumerator=controller.enum;turn.perspective=side
                    turn.private_king=next(s for s,p in pieces.items() if p==chess.Piece(chess.KING,side))
                    strategy=controller.strategy
                    parameters=dict(iterations=plan['fixedIterations'],time_budget_seconds=None,
                        i_sample_size=strategy._i_sample_size,max_actions=strategy._max_actions,
                        kluss_k=strategy._kluss_k,use_rust_eq=strategy._use_rust_eq,use_rust_tree=strategy._use_rust_tree)
                    assert parameters['i_sample_size']==32 and parameters['kluss_k']==2
                    try:
                        move=engine.choose_move(**parameters)
                        move=runtime.finish_king_guard(move)
                    except runtime.BudgetExpired:
                        assert stage=='interrupt' and trace.forced_at is not None
                        move=runtime.retained_move()
                        assert move is not None and turn.solution is not None
                    assert move in legal and turn.king_guard['completed']
                    assert not engine.carryover_infosets and not engine.carryover_subtree
                    fp=policy_fingerprint(engine)
                    assert fp['treeNodes']<=8192 and len(fp['roots'])<=32
                    if stage=='fixed':
                        if arm=='on' or not turn.interrupted:
                            assert fp['iterations']==plan['fixedIterations'] and not turn.interrupted
                        else:
                            stops=trace.report()['stops']
                            assert 0<fp['iterations']<plan['fixedIterations']
                            assert stops and all(x['operation']=='expand_node'
                                and x['reason']=='bounded tree capacity'
                                and x['nodes']<=8192 and x['nodes']+256>8192 for x in stops)
                    else:assert trace.forced_at is not None and turn.interrupted and fp['iterations']==trace.forced_at
                    result=dict(passed=True,arm=arm,stage=stage,before=before,
                        fingerprint=dict(**fp,move=move.uci(),risk=turn.king_guard['counts'],riskValues=turn.king_guard['values']),
                        trace=trace.report(),componentMs=engine.last_solution.component_ms,
                        seconds=time.monotonic()-start,privateInputsOnly=True,strengthEvidence=False,
                        interrupted=turn.interrupted,beliefWorlds=controller.enum.size)
            else:
                feature=read(ROOT/spec['feature'])
                if spec.get('privateProof'):
                    proof=read(ROOT/spec['privateProof']);assert proof['passed'] and proof['privateInputsOnly']
                    saved=next(c for c in proof['cases'] if c['id']==feature['id'])
                    assert hashlib.sha256((ROOT/spec['feature']).read_bytes()).hexdigest()==saved['sha256']
                    assert feature['rerootedCurrentSample']
                else:assert feature['privateInputsOnly']
                assert feature['color']==spec['side']
                for ply,text in enumerate(feature['observations']):
                    if str(ply-1) in feature['ownMoves']:controller.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                    controller.accept([text])
                assert controller.enum.digest==feature['originSnapshot']['digest']
                legal=controller.history.legal_moves()
                for fen in feature['roots']:
                    board=FowBoard(fen)
                    assert board.turn==side and observation(board,side)==controller.history.current
                    assert sorted(m.uci() for m in fow_moves(board))==sorted(m.uci() for m in legal)
                # Private development snapshots only; normal games never re-root.
                controller.enum=IdleBudgetEnumerator(side,spec['seed'],initial_fens=feature['roots'])
                engine.enumerator=controller.enum;controller.enum.advance(time.monotonic()+1.)
                assert controller.enum.native.finished() and controller.enum.size==len(feature['roots'])
                before=dict(snapshot=vars(controller.enum.snapshot).copy(),rng=repr(engine.rng.getstate()))
                trace.install();move,row=controller.play([],spec['clock'],2.)
                (output.parent/'decision.json').write_text(json.dumps(row,indent=2)+'\n')
                audit_decision(row,controller.history.current,spec['side']);audit_idle(row)
                assert row['source'] in ('search','search_checkpoint') and move in controller.history.legal_moves()
                assert row['snapshot']==before['snapshot']
                assert row['decisionSeconds']<=row['budgetSeconds']+.1
                assert row['kingGuard']['completed'] and controller.enum.rescue_end is None
                assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
                assert len(row['roots'])<=32 and row['treeNodes']<=8192
                assert bool(row.get('controlledGrowth',{}).get('enabled'))==(arm=='on')
                fp=policy_fingerprint(engine)
                result=dict(passed=True,arm=arm,stage=stage,before=before,
                    fingerprint=dict(**fp,move=move.uci()),trace=trace.report(),decision=row,
                    componentMs=engine.last_solution.component_ms,privateInputsOnly=True,
                    rerootedDiagnostic=True,strengthEvidence=False)
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
            assert engine._stockfish._engine.p.stdout.hard_kills==0
            done.append(result)
        finally:
            trace.close();controller.close()

    idle_adapter.main=decision
    runtime=output.parent/'runtime.json'
    runtime.write_text(json.dumps(dict(arms=dict(combined=dict(build=str(build.relative_to(ROOT)),combined=True)))))
    if arm=='parent':from benchmarks.misty_seed_once import adapter
    else:from benchmarks.misty_issue_combination import adapter
    sys.argv=[adapter.__file__,*(['--controlled-growth'] if arm=='on' else []),
        '--seed-once','--correctness-plan',str(runtime),'--correctness-arm','combined',
        *plan['baseFlags'],'--seed',str(spec['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1
    return done[0]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=('parent','off','on'),required=True)
    p.add_argument('--stage',choices=('fixed','interrupt','controller'),required=True)
    p.add_argument('--index',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.write_text(json.dumps(run(read(a.plan),a.arm,a.stage,a.index,a.output),indent=2)+'\n')


if __name__=='__main__':main()
