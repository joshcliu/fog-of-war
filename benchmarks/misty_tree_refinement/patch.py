"""Prepared, unvalidated Python-only patch for an isolated frozen source copy.

This does not modify or enable the running resolving candidate. A separate
registered remote diagnostic must verify its mechanics before any games.
"""
from pathlib import Path


RUNTIME_ADDITION = '''

# Explicit opt-in: a memory limit stops growth, not equilibrium refinement.
ENABLE_TREE_REFINEMENT = False

def expansion_allowed(eng):
    if not ENABLE_TREE_REFINEMENT or CURRENT is None:
        return True
    turn = CURRENT
    if getattr(turn, 'growth_frozen', False):
        return False
    # Match EqProxy's existing conservative successor reservation exactly.
    nodes = int(eng.tree_kluss_sizes()[0])
    if nodes + 256 > MAX_TREE_NODES:
        turn.growth_frozen = True
        turn.growth_frozen_nodes = nodes
        turn.growth_frozen_after_checkpoint = (turn.solution.iterations
            if turn.solution is not None else 0)
        return False
    return True
'''


def patch(source: Path):
    """Patch only the native-tree loop and add a disabled helper to its runtime."""
    gt = source / 'src/fow_chess/cfr/gt_cfr.py'
    text = gt.read_text()
    before, after = text.split('def solve_multiroot_rust_tree(', 1)
    anchor = '        if expansions_done < expansion_budget:'
    if after.count(anchor) != 1:
        raise ValueError('Expected exactly one expansion gate in native solver')
    after = after.replace(anchor,
        '        if expansions_done < expansion_budget and _bounded.expansion_allowed(eng):')
    runtime = source / 'src/fow_bounded.py'
    code = runtime.read_text()
    if 'def expansion_allowed(' in code:
        raise ValueError('Refuse to patch an already modified runtime')
    if "raise BudgetExpired('bounded tree capacity')" not in code:
        raise ValueError('Frozen capacity guard missing')
    # The original allocation guard remains intact as a backstop. No native
    # allocation policy, tree ceiling or turn deadline changes.
    gt.write_text(before + 'def solve_multiroot_rust_tree(' + after)
    runtime.write_text(code + RUNTIME_ADDITION)
