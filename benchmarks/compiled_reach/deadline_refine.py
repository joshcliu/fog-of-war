"""Opt-in clock-driven refinement of the frozen Wide Refinement experiment.

The archived 608-pass experiment stays reproducible. This patch keeps its
native solver, roots, memory ceiling and publication reserve, removing its
iteration/stability stops only when a bounded turn is explicitly opted in.
"""
from pathlib import Path

from benchmarks.opponent_slip.native import replace


RUNTIME = '''

# Experimental: a finite wall-clock allowance, rather than an iteration target.
ENABLE_DEADLINE_REFINEMENT = False

def deadline_refinement_active():
    return ENABLE_DEADLINE_REFINEMENT and CURRENT is not None

def refinement_iterations(maximum):
    if deadline_refinement_active():
        from itertools import count
        return count()
    return range(maximum)

def refinement_stop():
    if not deadline_refinement_active():
        return False
    # Keep the parent's measured readout/guard reserve. This is time available
    # to finish and publish the decision, not a solver-iteration target.
    if time.monotonic() >= CURRENT.search_deadline - .4:
        CURRENT.refinement_stop_reason = 'publication_reserve'
        return True
    return False
'''


def patch(source: Path):
    solver = source / 'src/fow_chess/cfr/gt_cfr.py'
    runtime = source / 'src/fow_bounded.py'
    text = solver.read_text()
    before, native = text.split('def solve_multiroot_rust_tree(', 1)
    native = replace(native, '    for t in range(iterations):',
                     '    for t in _bounded.refinement_iterations(iterations):')
    stop = """            if getattr(turn, 'growth_frozen', False) and (
                iters_completed >= 608 or time.monotonic() >= turn.search_deadline - 0.4
            ):
                break
            if len(strategy_history) >= _bounded.MAX_HISTORY:
                break"""
    native = replace(native, stop, """            turn.refinement_completed_iterations = iters_completed
            if _bounded.refinement_stop():
                # This readout is made from a complete iteration, before a
                # later operation can interrupt it. Store an independent copy.
                _bounded.checkpoint(_bounded_readout())
                break
            if not _bounded.deadline_refinement_active():
                if getattr(turn, 'growth_frozen', False) and (
                    iters_completed >= 608 or time.monotonic() >= turn.search_deadline - 0.4
                ):
                    break
                if len(strategy_history) >= _bounded.MAX_HISTORY:
                    break""")
    native = replace(native,
        '        if _es_on and t >= _es_min_iters and elapsed >= _es_min_s and t % _es_interval == 0:',
        '        if not _bounded.deadline_refinement_active() and _es_on and t >= _es_min_iters and elapsed >= _es_min_s and t % _es_interval == 0:')
    # Normal expiry of the solver's own allowance also publishes the latest
    # complete state. The independent whole-turn hard deadline still applies.
    native = replace(native, '    return _bounded_readout()', """    result = _bounded_readout()
    if _bounded.deadline_refinement_active():
        _bounded.checkpoint(result)
    return result""")
    text = before + 'def solve_multiroot_rust_tree(' + native
    code = runtime.read_text()
    assert 'ENABLE_DEADLINE_REFINEMENT' not in code
    compile(text, str(solver), 'exec')
    compile(code + RUNTIME, str(runtime), 'exec')
    solver.write_text(text)
    runtime.write_text(code + RUNTIME)
