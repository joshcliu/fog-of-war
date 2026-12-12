"""Telemetry postmortem and fresh clocked private-context qualification."""
import argparse
import fcntl
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.continual_search.exploration_probe import save


def audit_analysis(row,side):
    a=row['publishedAnalysis'];assert a['policy']==row['policy'] and a['value']==row['value']
    assert a['selected']==min(a['policy'],key=lambda m:(-a['policy'][m],m))
    assert 0<a['rootMass']<=1.+1e-12
    roots={r['root']:r for r in a['roots']};assert len(roots)==row['currentRoots']
    for g in a['groups']:
        entry=a['pMax']*g['alpha']*g['follow']+(1.-a['pMax'])*g['maxmargin']
        assert math.isclose(entry,g['entry'],abs_tol=1e-12)
        for root,q in zip(g['roots'],g['chance']):
            if root in roots: assert math.isclose(roots[root]['weight'],q*entry,abs_tol=1e-12)
    assert math.isclose(math.fsum(r['weight'] for r in roots.values()),a['rootMass'],abs_tol=1e-12)
    for move,value in a['actionValues'].items():
        recomputed=math.fsum(r['weight']*r['actionValues'][move] for r in roots.values())/a['rootMass']
        assert math.isclose(value,recomputed,abs_tol=1e-12)
        assert math.isfinite(value) and -1.-1e-12<=value<=1.+1e-12
    assert math.isclose(a['value'],math.fsum(p*a['actionValues'][m] for m,p in a['policy'].items()),abs_tol=1e-12)
    return dict(passed=True,roots=len(roots),actions=len(a['policy']),publicationIteration=a['iteration'])


def contracts(seed):
    import chess
    import fow_bounded as runtime
    from referee import FowBoard,observation,fow_moves
    from fow_chess.rules import ChessRules
    from fow_chess.engine_profile import PROFILES
    from research.continual_search.discovery import Session as Original
    from research.continual_search.discovery_reporting import Session
    from research.continual_search.bounded_discovery import select
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    PROFILES['v1.6'].apply_process_flags();rules=ChessRules()
    class Material:
        def evaluate(self,b,s):return rules.material_leaf_eval(b,s)
        def evaluate_children(self,b,s):return {}
    safe=FowBoard('k6r/8/8/8/8/8/3N4/3K4 w - - 0 1')
    threat=FowBoard('k2r4/8/8/8/8/8/3N4/3K4 w - - 0 1')
    legal=list(fow_moves(safe));view=observation(safe,True);results=[]
    for cls in (Original,Session):
        s=cls(True,seed,continual=False,balanced_exploration=True)
        m,r=s.solve([safe.fen()],view,None,legal,Material(),rules,iterations=32)
        m,r=s.reconsider([threat.fen()],view,legal,Material(),rules,iterations=64)
        results.append((m.uci(),r['policy'],r['value'],fingerprint(s.state.engine,s.state.roots,True)))
    assert results[0]==results[1], 'Telemetry altered the search'
    audit_analysis(r,True)
    # Deterministic clock injection tests partial publication, not elapsed speed.
    values=iter([0.,0.,2.,2.])
    x=select([threat.fen(),safe.fen()],[],chess.Move.from_uci('d2f3'),True,
             seed=seed,end=1.,clock=lambda:next(values))
    assert x['deadline'] and x['processed']==1 and x['directed']==[threat.fen()]
    old=s.state;old_report=r
    try:
        with runtime.Turn(time.monotonic()-1,time.monotonic()-1,0,'expired'):
            s.reconsider([],view,legal,Material(),rules,iterations=32)
    except runtime.BudgetExpired:pass
    else:raise AssertionError('Expected deadline')
    assert s.state is old and old_report['publishedAnalysis']['selected']==m.uci()
    return dict(passed=True,telemetryParity=True,weightedValuesChecked=True,
                partialProbeRetained=True,previousPolicyPreserved=True)


def initialize(plan,side,seed,out,label,cls,**kwargs):
    events=[];queued=time.monotonic()
    with (ROOT/plan['output']/'startup.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);start=time.monotonic()
        try:c=cls(side,seed,stage=lambda s:events.append(dict(stage=s,seconds=time.monotonic()-start)),**kwargs)
        except BaseException:
            save(out/(label+'-startup.json'),dict(passed=False,events=events,seconds=time.monotonic()-start));raise
        save(out/(label+'-startup.json'),dict(passed=True,events=events,seconds=time.monotonic()-start,waitSeconds=start-queued))
    return c


def accept_prefix(c,feature,stop):
    import chess
    for ply,text in enumerate(feature['observations'][:stop]):
        if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
        c.accept([text])


def postmortem(plan,index,out):
    import chess
    import fow_bounded as runtime
    from benchmarks.continual_search.controller_conditioned import Controller
    from research.continual_search.discovery_reporting import Session
    from benchmarks.misty_blueprint_summary.summary import canonical_move
    from referee import FowBoard,fow_moves
    case=plan['postmortems'][index];feature=json.loads((ROOT/case['private']).read_text())
    selected=json.loads((ROOT/case['selection']).read_text());expected=json.loads((ROOT/case['decision']).read_text())
    expected_first=json.loads((ROOT/case['initial']).read_text())
    side=feature['side']=='white';c=initialize(plan,side,case['seed'],out,'trace',Controller,continual=False)
    try:
        accept_prefix(c,feature,len(feature['observations']));legal=c.history.legal_moves()
        s=Session(side,case['searchSeed'],continual=False,balanced_exploration=True)
        sf=c.strategy._engine._stockfish;rules=c.strategy._engine.rules;now=time.monotonic()
        with runtime.Turn(now+120,now+120,len(c.enum.events),c.enum.digest):
            initial,first=s.solve(selected['initialFens'],c.history.current,None,legal,sf,rules,iterations=256)
            move,row=s.reconsider(selected['selected'],c.history.current,legal,sf,rules,iterations=512)
        save(out/'decision.json',dict(move=move.uci(),initialMove=initial.uci(),initialReport=first,report=row))
        assert initial.uci()==expected_first['move'] and first['policy']==expected_first['report']['policy']
        assert move.uci()==expected['move'] and row['policy']==expected['report']['policy']
        assert row['value']==expected['report']['value'], 'Not an exact postmortem reproduction'
        audit_analysis(first,side);audit_analysis(row,side)
        assert not row['deadline'] and row['iterations']==512
        eng=s.state.engine;replies=[]
        for root in s.state.current:
            b=FowBoard(eng.node_fen(root));keys,children=eng.node_children(root)
            pairs={canonical_move(rules.decode_action_key(k),b):n for k,n in zip(keys,children)}
            child=pairs[move];after=b.copy();after.push(move)
            king=after.king(side)
            captures=[m.uci() for m in fow_moves(after) if m.to_square==king] if after.king(not side) is not None else []
            if not captures:continue
            reply_keys,reply_children=eng.node_children(child)
            current=eng.current_strategy(eng.node_infoset(child),reply_keys) if reply_keys else []
            vals=dict(eng.root_child_values([child],side)[0]) if reply_keys else {}
            info=eng.node_infoset(child)
            replies.append(dict(root=root,fen=b.fen(),child=child,expanded=bool(reply_keys),
                immediateCaptures=captures,leafValue=eng.node_leaf_value(child),
                replies=[dict(move=canonical_move(rules.decode_action_key(k),after).uci(),probability=p,
                    value=vals[k],terminal=eng.node_is_terminal(n),regret=eng.regret_get(info,k))
                    for k,n,p in zip(reply_keys,reply_children,current)]))
        save(out/'danger-replies.json',replies)
        return dict(passed=True,exactFrozenDecisionReproduced=True,case=case['id'],
            selected=move.uci(),dangerRoots=len(replies),strengthEvidence=False,postmortemOnly=True)
    finally:c.close()


def clocked(plan,index,out):
    import chess
    from benchmarks.continual_search.controller_discovery import Controller
    from referee import FowBoard,observation,fow_moves
    case=plan['cases'][index];feature=json.loads((ROOT/case['path']).read_text());side=feature['side']=='white';results=[]
    for arm in case['order']:
        c=initialize(plan,side,case['seed'],out,arm,Controller,directed=arm=='directed')
        try:
            # Build the prior private endpoint off-clock, then charge the last
            # own/opponent observations and all decision work to this turn.
            split=max(1,len(feature['observations'])-2)
            accept_prefix(c,feature,split)
            c.enum.advance(time.monotonic()+plan['preparationSeconds'])
            assert c.enum.native.finished() and c.enum.size,'Prior private endpoint unavailable'
            assert str(split-1) in feature['ownMoves']
            c.own=chess.Move.from_uci(feature['ownMoves'][str(split-1)])
            move,row=c.play(feature['observations'][split:],case['clock'],2.)
            save(out/(arm+'-decision.json'),row)
            assert row['source']!='emergency','No completed initial policy'
            assert row['seconds']<=row['budgetSeconds']+plan['maxOvershootSeconds']
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert move in c.history.legal_moves()
            for phase in ('initialSearch','refinedSearch'):
                if row[phase]:audit_analysis(row[phase],side)
            assert row['search']['publishedAnalysis']['selected']==move.uci()
            assert row['search']['publishedAnalysis']['policy']==row['search']['policy']
            for r in row['search']['publishedAnalysis']['roots']:
                b=FowBoard(r['fen']);assert observation(b,side)==c.history.current and move in fow_moves(b)
            results.append(dict(arm=arm,move=move.uci(),seconds=row['seconds'],budget=row['budgetSeconds'],
                source=row['source'],beliefSeconds=row['beliefSeconds'],worlds=row['currentWorlds'],
                probed=row['discovery'].get('processed',0),added=len(row['addedFens']),
                witnesses=row['discovery'].get('witnessCount',0),initialIterations=row['initialSearch'].get('iterations',0),
                refinedIterations=row['refinedSearch'].get('iterations',0),error=row['error']))
        finally:c.close()
    return dict(passed=True,case=case['id'],arms=results,strengthEvidence=False,
                priorHistoryPreparedOffClock=True,lastTransitionAndDecisionCharged=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--mode',choices=['contracts','postmortem','clocked'],required=True);ap.add_argument('--index',type=int,default=0)
    a=ap.parse_args();plan=json.loads(a.plan.read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(ROOT/plan['stockfish'],enabled=True)
    try:
        result=contracts(plan['contractSeed']) if a.mode=='contracts' else globals()[a.mode](plan,a.index,a.output)
        save(a.output/'result.json',result)
    except BaseException as exc:save(a.output/'failure.json',dict(error=repr(exc)));raise


if __name__=='__main__':main()
