"""Prepared opt-in root-leaf refresh; private sampled roots are the only boards.

No playing integration is considered validated until the separate registered
UCI, default-off, interruption and full-controller preflight passes.
"""
from copy import deepcopy
import hashlib
import json
import time

from benchmarks.misty_tactical_refresh.transaction import (
    MIN_RESOLVE_ITERATIONS, refresh_deadline, select_actions, stage_batch,
)
from benchmarks.misty_tactical_refresh.uci import BatchEvaluator

LAST_REPORT = None


def new_turn():
    global LAST_REPORT
    LAST_REPORT = dict(enabled=True,attempted=False,committed=False,
        reason='no completed search checkpoint',queries=[],changedLeaves=0)


def report():
    return deepcopy(LAST_REPORT)


def policy_hash(solution):
    return hashlib.sha256(json.dumps(sorted((m.uci(),p) for m,p in
        solution.strategy_at_root.items()),separators=(',',':')).encode()).hexdigest()


def maybe_refresh(eng, root_ids, evaluator, perspective, rules, iteration):
    """At most once, after the first safe checkpoint, never on missing belief."""
    import chess
    import fow_bounded as bounded
    global LAST_REPORT
    turn=bounded.CURRENT
    if turn is None or turn.phase!='search' or turn.solution is None:
        raise ValueError('Refresh requires a completed current search policy')
    if getattr(turn,'issue16_attempted',False):
        raise ValueError('Only one tactical batch per turn')
    turn.issue16_attempted=True
    baseline=turn.solution
    if baseline.iterations!=iteration or iteration!=1:
        raise ValueError('Unexpected tactical insertion point')
    start=time.monotonic();original=turn.search_deadline
    deadline=refresh_deadline(start,original)
    LAST_REPORT=dict(enabled=True,attempted=True,committed=False,
        endpoint=turn.endpoint,digest=turn.digest,beforePolicySha256=policy_hash(baseline),
        oldIterations=iteration,rootCount=len(root_ids),selectedActions=[],queries=[],
        changedLeaves=0,reason='pending',seconds=0.)
    if deadline is None:
        LAST_REPORT.update(reason='insufficient solve reserve')
        return
    if not 1<=len(root_ids)<=32 or len(set(root_ids))!=len(root_ids):
        raise ValueError('Invalid root sample')
    staged=None
    backend=None
    turn.search_deadline=deadline
    try:
        maps=[];boards=[]
        for root in root_ids:
            bounded.check()
            keys,children=eng.node_children(root)
            if not keys or len(keys)!=len(children):
                raise ValueError('Unexpanded root in completed policy')
            mapping={rules.decode_action_key(key).uci():(key,child) for key,child in zip(keys,children,strict=True)}
            if len(mapping)!=len(keys):raise ValueError('Ambiguous root move encoding')
            maps.append(mapping);boards.append(rules.board_from_fen(eng.node_fen(root)))
        eligible=set(maps[0]).intersection(*(set(m) for m in maps[1:]))
        prepared={};capture_values={}
        pieces={chess.PAWN:1.,chess.KNIGHT:3.,chess.BISHOP:3.,chess.ROOK:5.,chess.QUEEN:9.,chess.KING:0.}
        for action in sorted(eligible):
            batch=[];captured=0.
            for mapping,board in zip(maps,boards,strict=True):
                bounded.check();key,child=mapping[action]
                if eng.node_is_terminal(child) or eng.node_children(child)[1]:break
                child_board=rules.board_from_fen(eng.node_fen(child))
                if not child_board.is_valid():break
                move=rules.decode_action_key(key)
                victim=board.piece_at(move.to_square)
                if victim is not None and victim.color!=board.turn:captured+=pieces[victim.piece_type]
                elif board.is_en_passant(move):captured+=1.
                batch.append((action,child,float(eng.node_leaf_value(child)),child_board.fen(en_passant='fen')))
            if len(batch)==len(root_ids):
                prepared[action]=batch;capture_values[action]=captured/len(root_ids)
        probabilities={m.uci():p for m,p in baseline.strategy_at_root.items()}
        selected=select_actions(probabilities,capture_values,prepared)
        LAST_REPORT.update(selectedActions=list(selected),
            selectedCaptureValues={a:capture_values[a] for a in selected},eligibleActions=len(prepared))
        if not selected:
            LAST_REPORT.update(reason='no common unexpanded valid leaf actions')
            return
        cells=[[prepared[a][i] for a in selected] for i in range(len(root_ids))]
        backend=BatchEvaluator(evaluator,perspective)
        def evaluate(fen):
            board=rules.board_from_fen(fen)
            # Keep the frozen exact king-capture override ahead of Stockfish.
            from fow_chess.cfr.leaf_eval import king_aware_leaf_enabled,king_capture_imminent
            value=king_capture_imminent(board,perspective) if king_aware_leaf_enabled() else None
            if value is not None:
                backend.records.append(dict(fen=fen,source='exact king-capture override',value=value))
                return value
            return backend.evaluate(board)
        staged=stage_batch(cells,evaluate,bounded.check)
        LAST_REPORT.update(reason='complete staged batch' if staged is not None else 'incomplete depth-4 score')
    except bounded.BudgetExpired:
        # Only the optional caller deadline is a refusal. A stalled engine or
        # hard kill is an infrastructure failure and must not be hidden.
        if time.monotonic()<deadline or evaluator._engine.p.stdout.hard_kills:
            raise
        LAST_REPORT.update(reason='optional refresh deadline')
    finally:
        turn.search_deadline=original
        if backend is not None:LAST_REPORT['queries']=deepcopy(backend.records)
        LAST_REPORT['seconds']=time.monotonic()-start
    if staged is None:
        return
    bounded.check()
    # Arm retention BEFORE the single native operation, so even a deadline
    # crossed immediately after an atomic commit cannot publish a stale solve.
    turn.issue16_previous=baseline
    turn.issue16_ready_at=iteration+MIN_RESOLVE_ITERATIONS
    LAST_REPORT.update(commitAttempted=True,requiredIterations=turn.issue16_ready_at)
    eng.refresh_leaf_values_atomic(list(staged))
    LAST_REPORT.update(committed=True,changedLeaves=sum(old!=new for _,old,new in staged),
        updatedLeaves=len(staged),reason='atomic update; awaiting re-solve',seconds=time.monotonic()-start)


def readout(solution):
    """Never publish changed-leaf values before the registered re-solve minimum."""
    import fow_bounded as bounded
    turn=bounded.CURRENT
    if turn is None or not hasattr(turn,'issue16_ready_at'):
        return solution
    if solution.iterations<turn.issue16_ready_at:
        if LAST_REPORT is not None:LAST_REPORT['retainedPreviousPolicy']=True
        return turn.issue16_previous
    if LAST_REPORT is not None:
        LAST_REPORT.update(resolvedIterations=solution.iterations-turn.issue16_previous.iterations,
            refreshedPolicyPublished=True,afterPolicySha256=policy_hash(solution))
    return solution
