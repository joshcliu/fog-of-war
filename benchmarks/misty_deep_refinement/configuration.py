"""Two explicit search changes on the idle-budget parent; unchanged native code."""
from dataclasses import asdict, replace
from benchmarks.misty_tree_refinement.configuration import configure as overlay_configure


def configure(stockfish, source, *, descendants=False, refinement=False):
    result = overlay_configure(stockfish, source, enabled=refinement, resolve_throughout=True)
    from fow_chess.engine_profile import PROFILES
    original = PROFILES['v1.6']
    assert original.kluss_k == 2 and original.i_sample_size == 32
    assert not original.structural_carry and not original.carryover_subtree
    if descendants:
        variant = replace(original, kluss_k=None)
        assert {k for k,v in asdict(original).items() if asdict(variant)[k] != v} == {'kluss_k'}
        PROFILES['v1.6'] = variant
    return dict(overlay=result, descendants=descendants, refinement=refinement)
