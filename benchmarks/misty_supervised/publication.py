"""Publish only fully extracted, current legal moves; never mutable search state."""
import copy
import math

def install(runtime,publish):
    remember=runtime.remember_move
    prepare=runtime.prepare_king_guard
    checkpoint=runtime.checkpoint
    def publish_policy():
        turn=runtime.CURRENT
        if turn is None or turn.solution is None or not turn.legal_moves:return
        enum=turn.enumerator;snapshot=enum.snapshot;enum.validate(snapshot)
        if snapshot.endpoint!=turn.endpoint or snapshot.digest!=turn.digest:raise ValueError('Stale policy checkpoint')
        import chess
        legal=set(turn.legal_moves);weights={};values={}
        def canonical(move):
            home=0 if turn.perspective else 56
            if move not in legal and move.from_square==turn.private_king==home+4 and move.to_square in (home,home+7):
                return chess.Move(home+4,home+(2 if move.to_square==home else 6))
            return move
        for move,value in turn.solution.action_values_at_root.items():
            move=canonical(move)
            if move in legal and math.isfinite(value):values[move]=float(value)
        for move,weight in turn.solution.strategy_at_root.items():
            move=canonical(move)
            if move in legal and math.isfinite(weight) and weight>0:weights[move]=weights.get(move,0.)+float(weight)
        if not weights:return
        # Provisional action only. Never sample or consume the playing RNG; the
        # ordinary completed decision still takes precedence when it arrives.
        move=min(weights,key=lambda m:(-weights[m],-values.get(m,0.),m.uci()))
        publish(dict(move=move.uci(),endpoint=snapshot.endpoint,digest=snapshot.digest,
            generation=snapshot.generation,worlds=snapshot.size,coverage=snapshot.coverage,
            stage='search_policy',kingGuardComplete=False,iterations=turn.solution.iterations))
    def emit():
        turn=runtime.CURRENT
        if turn is None or turn.completed_move is None:return
        # Read the existing complete risk table without changing its telemetry.
        original=turn.king_guard
        turn.king_guard=copy.deepcopy(original)
        try:
            move=runtime.retained_move()
            guard=copy.deepcopy(turn.king_guard)
        finally:turn.king_guard=original
        if move is not None:
            saved=turn.completed_move
            publish(dict(move=move.uci(),endpoint=saved.snapshot.endpoint,digest=saved.snapshot.digest,
                generation=saved.snapshot.generation,worlds=saved.snapshot.size,coverage=saved.snapshot.coverage,
                stage=saved.stage,kingGuardComplete=bool(guard and guard.get('completed'))))
    def wrapped_remember(*a,**kw):
        result=remember(*a,**kw);emit();return result
    def wrapped_prepare(*a,**kw):
        result=prepare(*a,**kw);emit();return result
    def wrapped_checkpoint(*a,**kw):
        result=checkpoint(*a,**kw);publish_policy();return result
    runtime.remember_move=wrapped_remember
    runtime.prepare_king_guard=wrapped_prepare
    runtime.checkpoint=wrapped_checkpoint
    # The pinned engine can hold a direct alias to the old function.
    import fow_chess.engine_v2 as engine
    for name,before,after in [('remember_move',remember,wrapped_remember),('prepare_king_guard',prepare,wrapped_prepare)]:
        if getattr(engine,name,None) is before:setattr(engine,name,after)
    return emit
