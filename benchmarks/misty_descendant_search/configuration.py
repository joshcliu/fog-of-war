"""One opt-in profile change on the frozen idle-budget parent.

All sampled roots share the current infoset and subtree carryover is disabled.
Selecting all their descendants is not a full off-infoset KLUSS implementation.
"""
from dataclasses import asdict, replace

from benchmarks.misty_resolve_throughout.configuration import configure as parent_configure


def configure(stockfish, enabled=False):
    result = parent_configure(stockfish, enabled=True)
    from fow_chess.engine_profile import PROFILES
    original = PROFILES['v1.6']
    assert original.kluss_k == 2
    assert not original.structural_carry and not original.carryover_subtree
    assert original.i_sample_size == 32 and original.gadget_opening_plies == 0
    if enabled:
        variant = replace(original, kluss_k=None)
        delta = {key for key, value in asdict(original).items()
                 if asdict(variant)[key] != value}
        assert delta == {'kluss_k'}
        PROFILES['v1.6'] = variant
    return dict(parent=result, enabled=enabled,
                profileDelta={'kluss_k': [2, None]} if enabled else {})


def install():
    # The existing idle/resolve entrypoints retain their controller and flags.
    # Resolve imports this hook at main() time, after installation.
    from benchmarks.misty_resolve_throughout import configuration as parent
    assert parent.configure is parent_configure, 'Configuration hook already changed'

    def apply(stockfish, enabled=False):
        assert enabled, 'Descendant search requires all-game resolving'
        return configure(stockfish, enabled=True)

    parent.configure = apply
