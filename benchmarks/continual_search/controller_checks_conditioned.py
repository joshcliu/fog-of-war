"""Private on-policy short episodes, not a tournament strength evaluation."""
import json
from pathlib import Path
import random
import time


def save(path,value):
    with Path(path).open('x') as f:json.dump(value,f,indent=2)


def contracts(seed):
    import chess
    import fow_bounded as runtime
    from fow_chess.rules import ChessRules
    from referee import FowBoard,fow_moves,observation
    from research.continual_search.session_conditioned import Session
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    rules=ChessRules();board=FowBoard();session=Session(True,seed)
    class Material:
        def evaluate(self,board,side):return rules.material_leaf_eval(board,side)
        def evaluate_children(self,board,side):return {}
    class Interrupted(Material):
        def evaluate_children(self,board,side):raise runtime.BudgetExpired('injected before expansion commit')
    engine=session._new_engine();root=engine.add_informed_root(board.fen(),None,884001)
    before=fingerprint(engine,[root],True);session.report={'expansions':0}
    try:session._expand(engine,root,Interrupted(),rules)
    except runtime.BudgetExpired:pass
    else:raise AssertionError('Expected injected deadline')
    assert before==fingerprint(engine,[root],True),'Interrupted evaluation mutated tree'
    session._expand(engine,root,Material(),rules)
    # First published decision must use a full current-root policy and exact
    # private actions, without access to a referee input besides the belief.
    move,row=session.solve([board.fen()],observation(board,True),None,list(fow_moves(board)),Material(),rules,iterations=16)
    assert move in fow_moves(board) and row['iterations']==16 and session.state is not None
    before=fingerprint(session.state.engine,session.state.roots,True)
    now=time.monotonic()
    with runtime.Turn(now-1,now-1,0,'injected'):
        try:session.solve([board.fen()],observation(board,True),None,list(fow_moves(board)),Material(),rules,iterations=16)
        except runtime.BudgetExpired:pass
        else:raise AssertionError('Expired turn returned new policy')
    assert session.state is None
    small=Session(True,seed+1,nodes=21)
    _,small_row=small.solve([board.fen()],observation(board,True),None,list(fow_moves(board)),Material(),rules,iterations=0)
    assert small_row['nodes']==21 and small.state is not None
    return dict(passed=True,exactInitialCapacityReservation=True,interruptedEvaluationLeavesTreeUnchanged=True,fullPrivatePolicy=True,
                expiredTurnDoesNotReuseWrongEndpoint=True,usesStockfish=False)


def episode(plan,index,out):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory,decode
    from benchmarks.continual_search.controller_conditioned import Controller
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    case=plan['cases'][index];side=case['side'];mode=case['continual']
    import fcntl
    events=[];queued=time.monotonic()
    with (Path(plan['output'])/'startup.lock').open('a') as startup_lock:
        fcntl.flock(startup_lock,fcntl.LOCK_EX)
        started=time.monotonic()
        controller=Controller(side,case['seed'],continual=mode,research_startup_seconds=plan['researchStartupSeconds'],native_boundary=case['nativeBoundary'],node_limit=plan['configuration']['nodeCap'],stage=lambda label:events.append(dict(stage=label,seconds=time.monotonic()-started)))
        startup_seconds=time.monotonic()-started
        save(out/'startup.json',dict(seconds=startup_seconds,waitSeconds=started-queued,events=events, researchAllowanceSeconds=plan['researchStartupSeconds'], normal13SecondLimitMet=startup_seconds<=13.))
    rng=random.Random(case['opponentSeed']);opponent=PrivateHistory(not side)
    board=FowBoard();pending=[observation(board,side)];opponent.accept(observation(board,not side))
    rows=[];clocks={True:180.,False:180.};reused=0;useful=0;failures=[]
    try:
        with (out/'decisions.jsonl').open('x') as log,(out/'referee-audit.jsonl').open('x') as truth,(out/'condition-audit.jsonl').open('x') as conditions,(out/'attempted-decisions.jsonl').open('x') as attempts:
            for ply in range(plan['plies']):
                if board.king(True) is None or board.king(False) is None:break
                if board.turn==side:
                    old=controller.session.state
                    old_fp=fingerprint(old.engine,old.roots,side) if old else None
                    private_inputs=list(pending)
                    try:
                        move,row=controller.play(pending,clocks[side],2.)
                    except BaseException as exc:
                        attempts.write(json.dumps(dict(ply=ply,privateInputs=private_inputs,error=repr(exc),search=dict(controller.session.report)))+'\n');attempts.flush()
                        raise
                    pending=[];row['privateInputs']=private_inputs
                    attempts.write(json.dumps(row)+'\n');attempts.flush()
                    # Audit after decision, never send true board to controller.
                    legal=set(fow_moves(board));assert move in legal
                    assert set(controller.history.legal_moves())==legal
                    assert row['seconds']<=row['budgetSeconds']+plan['maxOvershootSeconds']
                    assert row['uci']['hardKills']==row['uci']['restarts']==0
                    assert row['source']!='emergency','No current search policy completed'
                    assert row['search']['minGlobalEntryMass']>0
                    assert row['search']['mixedResolveMaxmargin']
                    clocks[side]-=row['seconds'];assert clocks[side]>0;clocks[side]+=2.
                    if old:assert fingerprint(old.engine,old.roots,side)==old_fp,'Old blueprint mutated'
                    if controller.session.condition_audit is not None:
                        from benchmarks.continual_search.condition_checks import audit
                        old_source,own,after_own,view=controller.session.condition_audit
                        result=audit(old_source.engine,old_source.current,side,own,old_source.view,after_own,view,repeats=plan['timingRepeats'])
                        result['ply']=ply;conditions.write(json.dumps(result)+'\n');conditions.flush()
                    state=controller.session.state
                    assert state is not None and state.view==observation(board,side)
                    for r in state.current:
                        assert observation(FowBoard(state.engine.node_fen(r)),side)==state.view
                    carried=row['search']['coldReason'] is None
                    reused+=carried;useful+=carried and row['search']['carriedExpanded']>0
                    if not mode:assert not carried and row['search']['carriedNodes']==0
                    row['oldBlueprintUnchanged']=True;row['currentRootsMatchPrivateView']=True
                    rows.append(row);log.write(json.dumps(row)+'\n');log.flush()
                else:
                    # Capture-greedy opponent reads only its own current view.
                    legal=opponent.legal_moves();_,pieces=decode(opponent.current)
                    weights={1:100,2:320,3:330,4:500,5:900,6:20000}
                    scores={m:weights.get(pieces[m.to_square].piece_type,0) if m.to_square in pieces else 0 for m in legal}
                    best=max(scores.values());move=rng.choice(sorted([m for m in legal if scores[m]==best],key=lambda m:m.uci()))
                truth.write(json.dumps(dict(ply=ply,fen=board.fen(en_passant='fen'),move=move.uci()))+'\n')
                board.push(move);pending.append(observation(board,side));opponent.accept(observation(board,not side))
        return dict(passed=True,nativeBoundary=case['nativeBoundary'],startupSeconds=startup_seconds,normalStartupQualified=startup_seconds<=13.,index=index,side=side,continual=mode,decisions=len(rows),
            reusedDecisions=reused,usefullyReusedDecisions=useful,
            coldReasons=[r['search']['coldReason'] for r in rows],
            maxSeconds=max(r['seconds'] for r in rows),maxBudgetOvershoot=max(r['seconds']-r['budgetSeconds'] for r in rows),
            expansions=sum(r['search']['expansions'] for r in rows),
            zeroEntranceReadouts=sum(r['search']['zeroEntranceReadouts'] for r in rows),
            maxNodes=max(r['search']['nodes'] for r in rows),
            minGlobalEntryMass=min(r['search']['minGlobalEntryMass'] for r in rows),
            maxmarginActivePasses=sum(r['search']['maxmarginActivePasses'] for r in rows),
            pureMaxmarginPasses=sum(r['search']['pureMaxmarginPasses'] for r in rows),
            endedWithKingCapture=board.king(True) is None or board.king(False) is None,
            strengthEvidence=False,onPolicy=True,privateDecisionsOnly=True)
    finally:controller.close()
