"""One preregistered support-discovery diagnostic, never a strength score."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.continual_search.exploration_probe import save, danger


def contracts(seed):
    import chess
    import fow_bounded as runtime
    from research.continual_search.discovery import Session, witnesses
    from research.continual_search.session_balanced import Session as Base
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    from referee import FowBoard, fow_moves, observation
    from fow_chess.rules import ChessRules
    from fow_chess.engine_profile import PROFILES
    PROFILES['v1.6'].apply_process_flags(); rules=ChessRules()
    class Material:
        def evaluate(self,b,side): return rules.material_leaf_eval(b,side)
        def evaluate_children(self,b,side): return {}
    evaluator=Material(); safe=FowBoard('k6r/8/8/8/8/8/3N4/3K4 w - - 0 1')
    threat=FowBoard('k2r4/8/8/8/8/8/3N4/3K4 w - - 0 1')
    view=observation(safe,True); legal=list(fow_moves(safe)); move=chess.Move.from_uci('d2f3')
    assert observation(threat,True)==view and move in legal
    choice=witnesses([safe.fen(),threat.fen()],[safe.fen()],move,True,seed=seed,additions=1)
    assert choice['directed']==[threat.fen()] and choice['selectedWitnesses']==1
    assert choice['random']==[threat.fen()] and choice['probeCount']==1
    runs=[]
    for cls in (Base,Session):
        s=cls(True,seed,continual=False,balanced_exploration=True)
        m,r=s.solve([safe.fen()],view,None,legal,evaluator,rules,iterations=32)
        runs.append((m.uci(),r['policy'],fingerprint(s.state.engine,s.state.roots,True)))
    assert runs[0]==runs[1], 'Inactive discovery changes baseline search'
    original=s.state; original_hash=runs[-1][-1]
    # Expired new work must not destroy the prior complete tree.
    try:
        with runtime.Turn(time.monotonic()-1,time.monotonic()-1,0,'contract'):
            s.reconsider([threat.fen()],view,legal,evaluator,rules,iterations=32)
    except runtime.BudgetExpired: pass
    else: raise AssertionError('Expired refinement was not rejected')
    assert s.state is original
    assert fingerprint(original.engine,original.roots,True)==original_hash
    m,r=s.reconsider([threat.fen()],view,legal,evaluator,rules,iterations=32)
    assert m in legal and r['newRoots']==1 and r['carriedNodes']>1
    assert r['groupPrior']==[.5,.5] and not r['posteriorSampling']
    assert fingerprint(original.engine,original.roots,True)==original_hash
    eng=s.state.engine
    assert len({eng.node_infoset(x) for x in s.state.current})==1
    assert len({eng.continual_history(x)[1] for x in s.state.current})==2
    assert len(s.state.current)==2
    audit_transfer(s)
    return dict(passed=True,inactiveParity=True,privateWitness=True,sameOwnInformation=True,
                distinctOpponentHistories=True,oldTreeUnchanged=True,deadlineKeepsPrevious=True,
                retainedStructure=True,equalGroupPrior=True,automaticGames=False)


def audit_transfer(session):
    a=session.refinement_audit; mapping=dict(a['mapping']); old=a['old'].engine; new=a['new']
    assert len(mapping)==len(set(mapping.values()))==old.memory_stats()['n_nodes']
    for before,after in mapping.items():
        assert old.node_fen(before)==new.node_fen(after)
        assert old.continual_history(before)==new.continual_history(after)
        assert old.node_is_terminal(before)==new.node_is_terminal(after)
        keys,kids=old.node_children(before); nk,nc=new.node_children(after)
        if keys:
            assert keys==nk and [mapping[x] for x in kids]==nc
        # An old leaf may have expanded during refinement. For unchanged
        # leaves the stored evaluator score must remain exactly preserved.
        if not nk: assert old.node_leaf_value(before)==new.node_leaf_value(after)
    return dict(passed=True,nodes=len(mapping),physicalHistoriesPreserved=True)


def private(plan,index,out):
    import chess
    import fow_bounded as runtime
    from research.continual_search.discovery import Session, witnesses, physical_key
    from benchmarks.continual_search.controller_conditioned import Controller
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    from referee import FowBoard, observation
    case=plan['cases'][index]; feature=json.loads((ROOT/case['path']).read_text())
    side=feature['side']=='white'; answers=[]; all_worlds=None; phase_fingerprint=None
    for arm in case['order']:
        events=[]; queue=time.monotonic()
        with (ROOT/plan['output']/'startup.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX); start=time.monotonic()
            try:
                c=Controller(side,case['seed'],continual=False,
                    stage=lambda label:events.append(dict(stage=label,seconds=time.monotonic()-start)))
            except BaseException:
                save(out/(arm+'-startup.json'),dict(passed=False,events=events,seconds=time.monotonic()-start));raise
            save(out/(arm+'-startup.json'),dict(passed=True,events=events,
                seconds=time.monotonic()-start,queueSeconds=start-queue))
        try:
            for ply,text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']: c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
            c.enum.advance(time.monotonic()+plan['preparationSeconds']); stats=c.enum.native.stats()
            assert c.enum.native.finished() and c.enum.size and not stats[4], 'Exact private reconstruction unavailable'
            worlds=sorted(c.enum.iter_positions())
            assert len({physical_key(f) for f in worlds})==len(worlds)
            if all_worlds is None:
                all_worlds=worlds; save(out/'belief-worlds.json',worlds)
            else: assert worlds==all_worlds, 'Arms reconstructed different beliefs'
            roots=random.Random(case['rootSeed']).sample(worlds,min(plan['roots'],len(worlds)))
            assert all(observation(FowBoard(f),side)==c.history.current for f in roots)
            legal=c.history.legal_moves(); sf=c.strategy._engine._stockfish; rules=c.strategy._engine.rules
            s=Session(side,case['searchSeed'],continual=False,roots=plan['roots'],
                      nodes=plan['nodes'],balanced_exploration=True)
            start=time.monotonic()
            with runtime.Turn(start+plan['searchSeconds'],start+plan['searchSeconds'],len(c.enum.events),c.enum.digest):
                initial,first=s.solve(roots,c.history.current,None,legal,sf,rules,iterations=plan['initialIterations'])
            save(out/(arm+'-initial.json'),dict(move=initial.uci(),report=first))
            assert first['iterations']==plan['initialIterations'] and not first['deadline']
            digest=fingerprint(s.state.engine,s.state.roots,side)
            if phase_fingerprint is None: phase_fingerprint=(initial.uci(),first['policy'],digest)
            else: assert phase_fingerprint==(initial.uci(),first['policy'],digest),'Initial search not identical'
            old=s.state; old_hash=digest
            start=time.monotonic()
            with runtime.Turn(start+plan['searchSeconds'],start+plan['searchSeconds'],len(c.enum.events),c.enum.digest):
                selection=witnesses(worlds,roots,initial,side,seed=case['discoverySeed'],
                    probe_limit=plan['probeLimit'],additions=plan['additions'],check=s.check)
                additions=[] if arm=='unchanged' else selection[arm]
                move,row=s.reconsider(additions,c.history.current,legal,sf,rules,iterations=plan['refineIterations'])
            save(out/(arm+'-selection.json'),dict(**selection,selected=additions,initialFens=roots))
            save(out/(arm+'-decision.json'),dict(move=move.uci(),report=row,privateInputsOnly=True,
                fixedIterationsNotEqualWallClock=True,normalGameBudget=False))
            assert row['iterations']==plan['refineIterations'] and not row['deadline']
            assert move in legal and sf.restart_count==sf._engine.p.stdout.hard_kills==0
            assert row['newRoots']==len(additions)
            assert fingerprint(old.engine,old.roots,side)==old_hash
            transferred=audit_transfer(s)
            support=[s.state.engine.node_fen(r) for r in s.state.current]
            assert {physical_key(f) for f in support}=={physical_key(f) for f in roots+additions}
            assert len(support)==len(roots)+len(additions)
            assert all(abs(v-1/len(support))<1e-12 for v in row['groupPrior'])
            # Post-decision audits read only hypothetical compatible positions.
            before=sum(danger(f,initial,side) for f in worlds)
            after=sum(danger(f,move,side) for f in worlds)
            policy_danger=sum(p*sum(danger(f,chess.Move.from_uci(m),side) for f in worlds)
                for m,p in row['policy'].items() if p>0)/len(worlds)
            audit=dict(arm=arm,move=move.uci(),initialMove=initial.uci(),worlds=len(worlds),
                rootsBefore=len(roots),rootsAfter=len(support),added=len(additions),
                witnessesFound=selection['witnessCount'],initialRootDanger=sum(danger(f,initial,side) for f in roots),
                addedInitialDanger=sum(danger(f,initial,side) for f in additions),
                initialBeliefDanger=before,finalBeliefDanger=after,policyBeliefDanger=policy_danger,
                initialSeconds=first['seconds'],discoverySeconds=selection['seconds'],refineSeconds=row['seconds'],
                iterations=first['iterations']+row['iterations'],nodes=row['nodes'],transfer=transferred,
                sfRestarts=sf.restart_count,hardKills=sf._engine.p.stdout.hard_kills,
                noMoveOverride=True,privateOnly=True,posteriorProbability=False)
            save(out/(arm+'-audit.json'),audit);answers.append(audit)
        finally: c.close()
    return dict(passed=True,id=case['id'],case=index,arms=answers,
                equalInitialSearch=True,privateOnly=True,strengthEvidence=False)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--index',type=int);ap.add_argument('--contracts',action='store_true')
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();plan=json.loads(a.plan.read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(ROOT/plan['stockfish'],enabled=True)
    try:
        value=contracts(plan['contractSeed']) if a.contracts else private(plan,a.index,a.output)
        save(a.output/'result.json',value)
    except BaseException as exc:
        save(a.output/'failure.json',dict(error=repr(exc)));raise


if __name__=='__main__': main()
