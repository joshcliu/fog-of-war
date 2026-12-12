"""Fixed-work exploration diagnostic on sealed private transcripts.

No referee position is supplied to a decision. These are historical diagnostic
contexts, not a held-out strength score or exact reproduction of a timed game.
"""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2); f.write('\n')


def contracts(seed):
    from research.continual_search.exploration_schedule import choose_root_role
    from research.continual_search.session_conditioned import Session as Original
    from research.continual_search.session_balanced import Session
    from research.continual_search.mixed_resolve import MixedResolve
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr.leaf_eval import king_aware_leaf_enabled
    from fow_chess.rules import ChessRules
    from referee import FowBoard, fow_moves, observation
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    import chess
    PROFILES['v1.6'].apply_process_flags()
    assert king_aware_leaf_enabled()
    schedules=[]
    for n in (1, 2, 3, 16, 31, 32, 33, 64, 128):
        roots=list(range(n)); old=[[0,0] for _ in roots]; new=[[0,0] for _ in roots]
        for i in range(6*n):
            r,p=choose_root_role(roots,i,False);old[r][p]+=1
            assert (r,p)==(roots[i%n],bool(i%2))
            r,p=choose_root_role(roots,i,True);new[r][p]+=1
            assert abs(new[r][0]-new[r][1])<=1
        assert all(c==[3,3] for c in new)
        if n%2==0: assert all(min(c)==0 for c in old)
        schedules.append(dict(roots=n,old=old,new=new))
    rules=ChessRules()
    class Material:
        def evaluate(self,b,side): return rules.material_leaf_eval(b,side)
        def evaluate_children(self,b,side): return {}
    boards=[FowBoard()]
    other=FowBoard();other.push(chess.Move.null());other.push_uci('a7a6');boards.append(other)
    parity=[]
    for count in (1,2):
        results=[]
        for cls in (Original,Session):
            s=cls(True,seed+count,continual=False)
            move,row=s.solve([b.fen() for b in boards[:count]],observation(boards[0],True),None,
                            list(fow_moves(boards[0])),Material(),rules,iterations=32)
            results.append((move.uci(),row['policy'],fingerprint(s.state.engine,s.state.roots,True)))
        assert results[0]==results[1],'Default-off search differs'
        parity.append(dict(roots=count,fingerprint=results[0][2]))
    # Rule-level negative control: the existing profile already values a king
    # capturable on the next ply as a loss. This is not a newly added guard.
    exposed=FowBoard('4r2k/8/8/8/8/8/8/4K3 b - - 0 1')
    assert rules.material_leaf_eval(exposed,True)==-1.
    assert rules.material_leaf_eval(exposed,False)==1.
    # Show only that valid floating arithmetic can exceed a strict boundary;
    # this cannot recover the missing offending value in the old crash log.
    record=dict(side=True,groups=[dict(information='a',roots=[0],supported=True,
        groupChance=1.,conditionalChance=[1.],opponentExitValue=1.0000000000000002)])
    try: MixedResolve(record,{0:0})
    except ValueError as exc: strict_rejection=str(exc)
    else: raise AssertionError('Expected frozen strict-boundary rejection')
    return dict(passed=True,schedules=schedules,defaultOffParity=parity,
                kingAwareAlreadyEnabled=True,kingExposureLeafCorrect=True,
                nearUnitStrictRejection=strict_rejection,oldCrashMagnitudeKnown=False)


def danger(fen, move, side):
    from referee import FowBoard
    b=FowBoard(fen);b.push(move)
    if b.king(not side) is None:
        return False  # An actual king capture ends the game immediately.
    king=b.king(side)
    return king is None or b.is_attacked_by(not side,king)


def private(plan,index,out):
    import chess
    import fow_bounded as runtime
    from benchmarks.continual_search.controller_conditioned import Controller
    from research.continual_search.session_balanced import Session
    from fow_chess.cfr.leaf_eval import king_aware_leaf_enabled
    from referee import FowBoard,observation
    case=plan['cases'][index];feature=json.loads((ROOT/case['path']).read_text())
    side=feature['side']=='white';answers=[];frozen_fens=None;all_fens=None
    for arm in case['order']:
        events=[];queue=time.monotonic()
        with (ROOT/plan['output']/'startup.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX);start=time.monotonic()
            try:
                c=Controller(side,case['seed'],continual=False,
                    stage=lambda label:events.append(dict(stage=label,seconds=time.monotonic()-start)))
            except BaseException:
                save(out/(arm+'-startup.json'),dict(passed=False,events=events,seconds=time.monotonic()-start));raise
            save(out/(arm+'-startup.json'),dict(passed=True,events=events,seconds=time.monotonic()-start,
                                                queueSeconds=start-queue))
        try:
            assert king_aware_leaf_enabled()
            for ply,text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:
                    c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
            start=time.monotonic();c.enum.advance(start+plan['preparationSeconds'])
            stats=c.enum.native.stats()
            assert c.enum.native.finished() and c.enum.size and not stats[4], 'Exact private reconstruction unavailable'
            worlds=sorted(c.enum.iter_positions())
            if all_fens is None:
                all_fens=worlds
                frozen_fens=random.Random(case['rootSeed']).sample(worlds,min(plan['roots'],len(worlds)))
                save(out/'root-inputs.json',dict(side=side,privateView=c.history.current,
                    fens=frozen_fens,allFensSha256=hashlib.sha256(json.dumps(worlds).encode()).hexdigest(),worlds=len(worlds)))
            else: assert worlds==all_fens,'Arms reconstructed different exact beliefs'
            assert all(observation(FowBoard(fen),side)==c.history.current for fen in frozen_fens)
            legal=c.history.legal_moves();s=Session(side,case['searchSeed'],continual=False,
                roots=plan['roots'],nodes=plan['nodes'],balanced_exploration=arm=='balanced')
            sf=c.strategy._engine._stockfish;rules=c.strategy._engine.rules
            start=time.monotonic()
            with runtime.Turn(start+plan['searchSeconds'],start+plan['searchSeconds'],len(c.enum.events),c.enum.digest):
                move,row=s.solve(frozen_fens,c.history.current,None,legal,sf,rules,iterations=plan['iterations'])
            save(out/(arm+'-decision.json'),dict(move=move.uci(),report=row,privateInputsOnly=True,
                fixedWorkDiagnostic=True,normalGameBudget=False))
            assert row['iterations']==plan['iterations'] and not row['deadline'],'Incomplete fixed-work solve'
            assert move in legal and sf.restart_count==sf._engine.p.stdout.hard_kills==0
            services=row['rootRoleServices'];assert len(services)==len(frozen_fens)
            if arm=='balanced': assert all(abs(v[0]-v[1])<=1 and min(v)>0 for v in services.values())
            state=s.state;eng=state.engine
            # Observation-consistent belief worlds only. No referee board is
            # passed back to policy, search, root selection or the evaluator.
            root_risk={m.uci():sum(danger(fen,m,side) for fen in frozen_fens) for m in legal}
            risk_all=sum(danger(fen,move,side) for fen in worlds)
            total=eng.memory_stats()['n_nodes'];frontier=0;exposed=0;wrong=0;exposed_expanded=0
            for nid in range(total):
                b=FowBoard(eng.node_fen(nid));expected=rules.royal_capture_imminent(b,side)
                childless=not eng.node_children(nid)[0];frontier+=childless
                if expected is not None:
                    exposed+=1;exposed_expanded+=not childless
                    if childless and not eng.node_is_terminal(nid):
                        # Native leaves are stored in the root perspective.
                        val=eng.node_leaf_value(nid)
                        wrong+=abs(val-expected)>1e-12
            audit=dict(arm=arm,move=move.uci(),worlds=len(worlds),sampledRoots=len(frozen_fens),
                selectedRootDangerCount=root_risk[move.uci()],selectedBeliefDangerCount=risk_all,
                rootDangerByAction=root_risk,rootRoleServices=services,frontier=frontier,nodes=total,
                exposedNodes=exposed,exposedExpanded=exposed_expanded,incorrectExposedFrontierValues=wrong,
                seconds=row['seconds'],iterations=row['iterations'],expansions=row['expansions'],
                startupSeconds=events[-1]['seconds'],fixedWorkNotStrength=True)
            save(out/(arm+'-audit.json'),audit);answers.append(audit)
        finally:c.close()
    return dict(passed=True,id=case['id'],case=index,arms=answers,privateOnly=True,
                strengthEvidence=False,pairedRoots=True,pairedSearchSeed=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--index',type=int);ap.add_argument('--contracts',action='store_true')
    ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    plan=json.loads(args.plan.read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(ROOT/plan['stockfish'],enabled=True)
    try:
        result=contracts(plan['contractSeed']) if args.contracts else private(plan,args.index,args.output)
        save(args.output/'result.json',result)
    except BaseException as exc:
        save(args.output/'failure.json',dict(error=repr(exc)));raise


if __name__=='__main__':main()
