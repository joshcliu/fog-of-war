"""Opt-in growing search with evaluate-before-publish expansion transactions.

Apply only to a disposable copy of the frozen Wide Refinement source. The
evaluator can expire without changing the tree. Once its complete values are
available, a small native expansion and seeding transaction cannot be split by
the Python deadline proxy. Unexpected errors are not swallowed.
"""
from pathlib import Path

from benchmarks.compiled_reach.standby_refine import patch as standby_patch
from benchmarks.opponent_slip.native import replace


RUNTIME = '''

# All new behavior is opt-in; the frozen release and its clocks are unchanged.
ENABLE_STAGED_EXPANSION = False
ENABLE_ANYTIME_GROWTH = False
GROWTH_NODE_CEILING = 262144  # memory failsafe, not a requested work count

def anytime_growth_active():
    return ENABLE_ANYTIME_GROWTH and deadline_refinement_active()

def search_node_ceiling():
    return GROWTH_NODE_CEILING if anytime_growth_active() else MAX_TREE_NODES

def expansion_budget_available(done, maximum):
    return anytime_growth_active() or done < maximum

def finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white):
    # Evaluate externally first, then commit one bounded complete node. Calling
    # the raw engine here suppresses ONLY the proxy's mid-transaction checks.
    # Capacity is still checked and no UCI/model inference occurs in this block.
    import math
    if any(not math.isfinite(float(v)) for v in child_evals.values()):
        raise ValueError('non-finite staged child value')
    check()
    raw = eng.engine if isinstance(eng, EqProxy) else eng
    nodes = int(raw.tree_kluss_sizes()[0])
    if nodes + 256 > search_node_ceiling():
        raise BudgetExpired('bounded tree capacity')
    start = time.monotonic()
    children = raw.expand_node(node_id, persp_white)
    if len(children) > 256:
        raise RuntimeError('native expansion violated successor bound')
    values = []
    for frm, to, promo, cid, terminal, terminal_value, _wk, _bk in children:
        if terminal:
            value = terminal_value
        else:
            move = rules.make_move(frm, to, promo)
            value = child_evals.get(move)
            if value is None:
                value = rules.material_leaf_eval(rules.board_from_fen(raw.node_fen(cid)), perspective)
        if not math.isfinite(float(value)):
            raise ValueError('non-finite expansion seed')
        values.append(value)
    if children:
        raw.seed_expansion(node_id, values, persp_white)
    if CURRENT is not None:
        CURRENT.atomic_expansions = getattr(CURRENT, 'atomic_expansions', 0) + 1
        CURRENT.atomic_expansion_max_seconds = max(
            getattr(CURRENT, 'atomic_expansion_max_seconds', 0.), time.monotonic()-start)
    # A deadline that arrived during this small transaction is observed only
    # after its leaf values are complete, never between expansion and seeding.
    check()
    return len(children)
'''


def patch(source: Path):
    standby_patch(source)
    runtime = source/'src/fow_bounded.py'
    code = runtime.read_text()
    code = code.replace('> MAX_TREE_NODES:', '> search_node_ceiling():')
    assert code.count('> search_node_ceiling():') == 2
    code = replace(code,
        "    if callback is None or getattr(turn, 'decision_primed', False):\n        return\n    turn.decision_primed = True",
        """    if callback is None:
        return
    top = max(solution.strategy_at_root, key=solution.strategy_at_root.get, default=None)
    if getattr(turn, 'decision_primed', False):
        if not anytime_growth_active() or top == getattr(turn, 'last_primed_top', None):
            return
    turn.decision_primed = True
    turn.last_primed_top = top
    turn.decision_refreshes = getattr(turn, 'decision_refreshes', 0) + 1""")
    runtime.write_text(code+RUNTIME)
    solver = source/'src/fow_chess/cfr/gt_cfr.py'
    code = solver.read_text()
    start = code.index('    children = eng.expand_node(node_id, persp_white)', code.index('def _rust_expand_and_seed('))
    addition = '''    if _bounded.ENABLE_STAGED_EXPANSION:
        # No tree mutation precedes this cancellable evaluator operation.
        board = rules.board_from_fen(eng.node_fen(node_id))
        child_evals = (stockfish_eval.evaluate_children(board, perspective)
                       if rules.is_search_valid(board) else {})
        return _bounded.finish_expansion(eng, node_id, child_evals, perspective, rules, persp_white)
'''
    code = code[:start]+addition+code[start:]
    before, native = code.split('def solve_multiroot_rust_tree(', 1)
    native = replace(native, 'if expansions_done < expansion_budget and _bounded.expansion_allowed(eng):',
        'if _bounded.expansion_budget_available(expansions_done, expansion_budget) and _bounded.expansion_allowed(eng):')
    anchor = '    _es_on = os.environ.get("FOW_V2_EARLY_STOP")'
    native = replace(native, anchor,
        '    if _bounded.anytime_growth_active():\n        _kluss_soft = True\n'+anchor)
    code = before+'def solve_multiroot_rust_tree('+native
    compile(code,str(solver),'exec')
    compile(runtime.read_text(),str(runtime),'exec')
    solver.write_text(code)
