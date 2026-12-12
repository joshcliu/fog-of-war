"""Save a fully checked decision before spending the rest of the turn refining.

Guard risk tables depend on the current belief and move, not solver iterations.
Cache only complete per-move risks inside one Turn. Never transfer them to a
different observation. The initial decision and the native solve share a clock.
"""
from pathlib import Path
from textwrap import indent

from benchmarks.compiled_reach.deadline_refine import patch as deadline_patch
from benchmarks.opponent_slip.native import replace


ADDITION = '''

def turn_risk_cache(name):
    if not deadline_refinement_active():
        return {}
    caches = getattr(CURRENT, 'completed_risk_tables', None)
    if caches is None:
        caches = CURRENT.completed_risk_tables = {}
    return caches.setdefault(name, {})

def complete_decision(solution, move, guard_start):
    if not deadline_refinement_active():
        return move
    from copy import deepcopy
    turn = CURRENT
    # The adapter also performs this step at publication; the guard is
    # idempotent and is stored with the exact policy that supplied its values.
    move = finish_king_guard(move)
    complete = (all(g['completed'] for g in turn.guards[guard_start:])
        and (not ENABLE_KING_GUARD or bool(turn.king_guard and turn.king_guard.get('completed')))
        and move in turn.legal_moves)
    if complete:
        turn.fully_checked_decision = dict(move=move, iterations=solution.iterations,
            endpoint=turn.endpoint, digest=turn.digest, king_guard=deepcopy(turn.king_guard))
        turn.used_checked_checkpoint = False
    elif getattr(turn, 'fully_checked_decision', None) is not None:
        kept = turn.fully_checked_decision
        if (kept['endpoint'],kept['digest']) != (turn.endpoint,turn.digest):
            raise ValueError('stale complete decision')
        move = kept['move']
        turn.king_guard = deepcopy(kept['king_guard'])
        turn.used_checked_checkpoint = True
    return move

def prime_complete_decision(solution):
    if not deadline_refinement_active():
        return
    turn = CURRENT
    callback = getattr(turn, 'decision_callback', None)
    if callback is None or getattr(turn, 'decision_primed', False):
        return
    turn.decision_primed = True
    phase = turn.phase
    try:
        turn.phase = 'commit'
        callback(solution)
    finally:
        turn.phase = phase
'''


def patch(source: Path):
    deadline_patch(source)
    engine = source/'src/fow_chess/engine_v2.py'
    text = engine.read_text()
    start = text.index('        # === Stage 4: extract')
    end = text.index('\n    def _prefer_immediate_royal_capture', start)
    block = text[start:end]
    assert block.rstrip().endswith('return move')
    body = '        guard_start = len(_bounded.CURRENT.guards) if _bounded.active() else 0\n'+block
    body = replace(body, '        return move',
                   '        return _bounded.complete_decision(solution, move, guard_start)')
    nested = '        def finish_solution(solution):\n'+indent(body, '    ')+'\n'
    text = text[:start]+'        return finish_solution(solution)\n'+text[end:]
    anchor = '        # === Stage 3: search'
    callback = '''        if _bounded.deadline_refinement_active():
            def prime(solution):
                count = self.moves_chosen
                state = self.rng.getstate()
                try:
                    finish_solution(solution)
                finally:
                    self.moves_chosen = count
                    self.rng.setstate(state)
            _bounded.CURRENT.decision_callback = prime

'''
    text = replace(text, anchor, nested+callback+anchor)
    text = replace(text, '            _risk_cache: dict[str, tuple[float, bool]] = {}',
                   "            _risk_cache = _bounded.turn_risk_cache('material')")
    text = replace(text, '            cache: dict[str, tuple[float, float, float]] = {}',
                   "            cache = _bounded.turn_risk_cache('catastrophe')")
    compile(text, str(engine), 'exec')
    engine.write_text(text)
    runtime = source/'src/fow_bounded.py'
    code = runtime.read_text()
    anchor = '            root_ids=list(solution.root_ids))'
    code = replace(code, anchor, anchor+'\n        prime_complete_decision(CURRENT.solution)')
    anchor = 'def retained_move():\n'
    code = replace(code, anchor, anchor+'''    if deadline_refinement_active() and getattr(CURRENT, 'fully_checked_decision', None):
        kept = CURRENT.fully_checked_decision
        if (kept['endpoint'],kept['digest']) != (CURRENT.endpoint,CURRENT.digest):
            raise ValueError('stale complete decision')
        CURRENT.used_checked_checkpoint = True
        return kept['move']
''')
    compile(code+ADDITION,str(runtime),'exec')
    runtime.write_text(code+ADDITION)
