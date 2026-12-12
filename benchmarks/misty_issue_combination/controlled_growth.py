"""Prepared, unvalidated issue-5 overlay for a separate frozen source copy.

Not wired to a playing adapter. Registration and remote preflight must precede
games. The patch defaults off; activation belongs to a single-engine process.
It changes neither the native library nor the released parent archive.
"""
from hashlib import sha256
from pathlib import Path


SOURCE_HASHES = {
    "src/fow_bounded.py": "8b8985ac49f0ee3f2f97a76d097538d1068af79d3e1b6ad6f13d8b5e925ede5a",
    "src/fow_chess/cfr/gt_cfr.py": "9d31454767ccb1d4aaf6aacec50bcdd84b5d4bade067a6f41ecca74039ea1a07",
}
EXPANSION_CAP = 100

RUNTIME_ADDITION = '''

# Issue-5 research overlay. Explicit single-engine-process opt-in only.
ISSUE5_CONTROLLED_GROWTH = False

def issue5_expansion_allowed(engine):
    if not ISSUE5_CONTROLLED_GROWTH:
        return True
    if CURRENT is None:
        raise RuntimeError('Controlled growth requires an active bounded turn')
    turn = CURRENT
    if getattr(turn, 'issue5_growth_frozen', False):
        return False
    # Same conservative successor reservation as the unchanged EqProxy guard.
    nodes = int(engine.tree_kluss_sizes()[0])
    if nodes + 256 > MAX_TREE_NODES:
        turn.issue5_growth_frozen = True
        turn.issue5_growth_frozen_nodes = nodes
        return False
    return True
'''


def prepare_texts(source: Path):
    """Validate every input before producing the two proposed file contents."""
    source = Path(source).resolve()
    original = {}
    for relative, expected in SOURCE_HASHES.items():
        data = (source / relative).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'Unexpected frozen parent: {relative}')
        original[relative] = data.decode('utf-8')
    solver_path = 'src/fow_chess/cfr/gt_cfr.py'
    prefix, native = original[solver_path].split('def solve_multiroot_rust_tree(', 1)
    anchor = '        if expansions_done < expansion_budget:'
    if native.count(anchor) != 1:
        raise ValueError('Native expansion gate changed')
    native = native.replace(anchor, anchor[:-1] + ' and _bounded.issue5_expansion_allowed(eng):')
    # The native solver's existing counter includes root bootstrap expansions.
    # With the frozen 32 roots, at most 68 further successful expansions remain.
    return {
        solver_path: prefix + 'def solve_multiroot_rust_tree(' + native,
        'src/fow_bounded.py': original['src/fow_bounded.py'] + RUNTIME_ADDITION,
    }


def patch_isolated_copy(source: Path):
    """Apply only to an isolated extracted source; caller owns its build lock."""
    source = Path(source).resolve()
    contents = prepare_texts(source)
    for relative, text in contents.items():
        (source / relative).write_text(text, encoding='utf-8')
    return {relative: sha256(text.encode('utf-8')).hexdigest()
            for relative, text in contents.items()}


def configure_engine(engine, runtime, *, enabled=False):
    """Apply per-engine soft selection and budget; no process environment edits.

    Call after constructing the frozen strategy, before its first turn, and
    before binding any second engine in that process. The runtime flag exists
    only in the isolated source prepared above. Engine reset/adapter integration
    still needs an explicit preflight contract before this can be used in games.
    """
    if not hasattr(runtime, 'ISSUE5_CONTROLLED_GROWTH'):
        raise ValueError('Missing isolated issue-5 overlay')
    if runtime.ISSUE5_CONTROLLED_GROWTH or runtime.CURRENT is not None:
        raise ValueError('Configure only once before any active turn')
    before = (engine._expansion_budget, engine._kluss_soft)
    if before != (2000, None):
        raise ValueError(f'Unexpected parent expansion configuration: {before!r}')
    if enabled:
        engine._expansion_budget = EXPANSION_CAP
        engine._kluss_soft = True
        runtime.ISSUE5_CONTROLLED_GROWTH = True
    return {
        'enabled': enabled,
        'expansionBudget': engine._expansion_budget,
        'softSelection': engine._kluss_soft,
        'refineAtNodeCeiling': enabled,
        'defaultChanged': False,
    }
