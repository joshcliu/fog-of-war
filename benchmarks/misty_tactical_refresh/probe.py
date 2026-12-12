"""Prepared real-UCI and private-controller validation for the B/AB overlay."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_issue_combination.probe_v2 import policy_fingerprint
from benchmarks.misty_issue_combination.stop_probe import StopTrace


def read(path):return json.loads(Path(path).read_text())


def run(plan,arm,stage,index,output):
    growth=arm in ('a-parent','a','ab')
    tactical=arm in ('b','ab')
    build=ROOT/(plan['parentBuild']+('/candidate' if arm=='a-parent' else '/parent')
        if arm in ('parent','a-parent') else plan['build']+'/candidate')
    spec=(plan[stage+'Case'] if stage in ('uci','interrupt') else
        plan['controllerCases' if stage=='controller' else 'fixedCases'][index])
    manifest=read(ROOT/plan['manifest'])
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done=[]

    def decision():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        import chess
        import fow_bounded as bounded
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_tactical_refresh import runtime as refresh
        from benchmarks.misty_bridge.adapter import decode
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from referee import FowBoard,observation,fow_moves
        side=spec['side']=='white';c=Controller(side,spec['seed']);e=c.strategy._engine
        assert (e._expansion_budget,e._kluss_soft)==((100,True) if growth else (2000,None))
        assert bool(getattr(bounded,'ISSUE16_TACTICAL_REFRESH',False))==tactical
        trace=StopTrace(bounded);original_refresh=getattr(bounded,'issue16_refresh',None)
        forced=[]
        try:
            if stage=='uci':
                from benchmarks.misty_tactical_refresh.uci import BatchEvaluator
                from benchmarks.misty_tactical_refresh.transaction import Score,normalized
                assert not tactical and not growth
                sf=e._stockfish
                with bounded.Turn(time.monotonic()+12.,time.monotonic()+10.,0,'uci-contract'):
                    board=chess.Board();depth1=sf.evaluate(board,side)
                    cache_before=dict(sf._eval_cache);children_before=dict(sf._children_cache)
                    evaluator=BatchEvaluator(sf,side);v=evaluator.evaluate(board)
                    assert v is not None and evaluator.records[-1]['depth']>=4
                    record=evaluator.records[-1]
                    assert v==normalized(Score(record['depth'],record['kind'],record['rawScore'],False),
                        to_move=board.turn,perspective=side,scale=sf.tanh_scale_cp)
                    assert evaluator.evaluate(board)==v and len(evaluator.records)==1
                    assert sf._eval_cache==cache_before and sf._children_cache==children_before
                    assert sf.evaluate(board,side)==depth1 and sf._engine._leaf_depth==1
                    # Force cancellation AFTER an actual go write, then require a
                    # later ordinary uncached request to drain the old bestmove.
                    cancel=BatchEvaluator(sf,side);client=sf._engine;send=client._send
                    reader=client.p.stdout;prior=(reader.stops,reader.drains,reader.hard_kills)
                    def send_then_expire(text):
                        send(text)
                        if text.startswith('go '):bounded.CURRENT.search_deadline=time.monotonic()-1e-6
                    client._send=send_then_expire
                    try:
                        try:cancel.evaluate(board)
                        except bounded.BudgetExpired:pass
                        else:raise AssertionError('Expected in-flight cancellation')
                    finally:
                        client._send=send;bounded.CURRENT.search_deadline=time.monotonic()+3.
                    assert not cancel.cache and reader.pending and reader.stops==prior[0]+1
                    board.push_uci('e2e4');following=sf.evaluate(board,side)
                    assert math.isfinite(following) and not reader.pending and reader.drains==prior[1]+1
                    assert reader.hard_kills==prior[2] and sf.restart_count==sf.fallback_count==0
                    done.append(dict(passed=True,stage=stage,arm=arm,realDepth4=record,
                        depth1CacheUnchanged=True,oldResponseDrained=True,noHardKills=True,
                        strengthEvidence=False,newGames=0))
                return
            if stage=='controller':
                feature=read(ROOT/spec['feature']);proof=read(ROOT/spec['privateProof'])
                assert proof['passed'] and proof['privateInputsOnly'] and feature['rerootedCurrentSample']
                saved=next(x for x in proof['cases'] if x['id']==feature['id'])
                assert hashlib.sha256((ROOT/spec['feature']).read_bytes()).hexdigest()==saved['sha256']
                assert feature['color']==spec['side']
                for ply,text in enumerate(feature['observations']):
                    if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                    c.accept([text])
                assert c.enum.digest==feature['originSnapshot']['digest']
                legal=c.history.legal_moves()
                for fen in feature['roots']:
                    b=FowBoard(fen);assert b.turn==side and observation(b,side)==c.history.current
                    assert sorted(m.uci() for m in fow_moves(b))==sorted(m.uci() for m in legal)
                c.enum=IdleBudgetEnumerator(side,spec['seed'],initial_fens=feature['roots'])
                e.enumerator=c.enum;c.enum.advance(time.monotonic()+1.)
                assert c.enum.native.finished() and c.enum.size==len(feature['roots'])
                before=dict(snapshot=vars(c.enum.snapshot).copy(),rng=repr(e.rng.getstate()))
                trace.install();move,row=c.play([],spec['clock'],2.)
                (output.parent/'decision.json').write_text(json.dumps(row,indent=2)+'\n')
                audit_decision(row,c.history.current,spec['side']);audit_idle(row)
                assert row['source'] in ('search','search_checkpoint') and move in legal
                assert row['snapshot']==before['snapshot'] and row['kingGuard']['completed']
                assert row['decisionSeconds']<=row['budgetSeconds']+.1
                assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
                assert bool(row.get('tacticalRefresh',{}).get('enabled'))==tactical
                report=refresh.report() if tactical else None
                result=dict(decision=row,rerootedDiagnostic=True)
            else:
                case=read(ROOT/spec['path'])
                assert set(case)=={'side','endpoint','events'} and case['side']==spec['side']
                for ply,event in enumerate(case['events']):
                    assert set(event)<={'kind','observation','ownMove'}
                    assert event['kind']==('initial' if ply==0 else 'own' if ply%2 else 'opponent')
                    assert len(event['observation'])==64 and not set(event['observation'])-set('?-PNBRQKpnbrqk')
                    if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                    c.accept([event['observation']])
                c.enum.advance(time.monotonic()+plan['beliefFixtureSeconds'])
                assert c.enum.native.finished() and 0<c.enum.size<=32 and c.enum.snapshot.coverage=='exact'
                legal=c.history.legal_moves();_,pieces=decode(c.history.current)
                before=dict(snapshot=vars(c.enum.snapshot).copy(),rng=repr(e.rng.getstate()))
                if stage=='interrupt':
                    assert tactical and arm=='b'
                    def force_after_batch(*args):
                        answer=original_refresh(*args)
                        assert refresh.report()['committed'],'Interruption fixture did not commit'
                        forced.append(refresh.report()['beforePolicySha256'])
                        bounded.CURRENT.search_deadline=time.monotonic();bounded.check()
                        return answer
                    bounded.issue16_refresh=force_after_batch
                trace.install();refresh.new_turn();start=time.monotonic()
                with bounded.Turn(start+60.,start+50.,len(c.enum.events),c.enum.digest) as turn:
                    turn.legal_moves=tuple(legal);turn.enumerator=c.enum;turn.perspective=side
                    turn.private_king=next(s for s,p in pieces.items() if p==chess.Piece(chess.KING,side))
                    strategy=c.strategy
                    try:
                        move=e.choose_move(iterations=plan['fixedIterations'],time_budget_seconds=None,
                            i_sample_size=32,max_actions=strategy._max_actions,kluss_k=2,
                            use_rust_eq=True,use_rust_tree=True)
                        move=bounded.finish_king_guard(move)
                    except bounded.BudgetExpired:
                        assert stage=='interrupt' and forced
                        move=bounded.retained_move();assert move is not None
                    assert move in legal and turn.king_guard['completed']
                    report=refresh.report() if tactical else None
                    if stage=='interrupt':
                        assert turn.interrupted and e.last_solution.iterations==1
                        assert refresh.policy_hash(e.last_solution)==forced[0]
                    elif turn.interrupted:
                        stops=trace.report()['stops'];assert stops
                        assert all(x['operation']=='expand_node' and x['reason']=='bounded tree capacity'
                            and x['nodes']<=8192 and x['nodes']+256>8192 for x in stops)
                    else:assert e.last_solution.iterations==plan['fixedIterations']
                    result=dict(interrupted=turn.interrupted,seconds=time.monotonic()-start,
                        retainedPolicyVerified=bool(forced),beliefWorlds=c.enum.size)
            fp=policy_fingerprint(e);assert fp['treeNodes']<=8192 and len(fp['roots'])<=32
            if tactical and report.get('committed') and e.last_solution.iterations>=report['requiredIterations']:
                assert report.get('refreshedPolicyPublished') and report['resolvedIterations']>=32
            if tactical and report.get('commitAttempted') and e.last_solution.iterations<report['requiredIterations']:
                assert refresh.policy_hash(e.last_solution)==report['beforePolicySha256']
            assert e._stockfish.fallback_count==e._stockfish.restart_count==0
            assert e._stockfish._engine.p.stdout.hard_kills==0
            result.update(passed=True,arm=arm,stage=stage,before=before,fingerprint=dict(**fp,move=move.uci()),
                trace=trace.report(),refresh=report,privateInputsOnly=True,strengthEvidence=False,newGames=0)
            done.append(result)
        finally:
            trace.close();c.close()
            if original_refresh is not None:bounded.issue16_refresh=original_refresh

    idle_adapter.main=decision
    route=output.parent/'runtime.json';route.write_text(json.dumps(dict(arms=dict(combined=dict(build=str(build.relative_to(ROOT)),combined=True)))))
    if arm=='parent':from benchmarks.misty_seed_once import adapter
    elif arm=='a-parent':from benchmarks.misty_issue_combination import adapter
    else:from benchmarks.misty_tactical_refresh import adapter
    sys.argv=[adapter.__file__,*(['--controlled-growth'] if growth else []),
        *(['--tactical-refresh'] if tactical else []),'--seed-once','--correctness-plan',str(route),
        '--correctness-arm','combined',*plan['baseFlags'],'--seed',str(spec['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1;return done[0]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=('parent','a-parent','off','a','b','ab'),required=True)
    p.add_argument('--stage',choices=('uci','fixed','interrupt','controller'),required=True)
    p.add_argument('--index',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    result=run(read(a.plan),a.arm,a.stage,a.index,a.output)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')


if __name__=='__main__':main()
