"""One isolated profile delta; no native, belief, clock or guard change."""
from dataclasses import asdict, replace
from benchmarks.misty_deadline_contract.adapter import configure as base_configure


def configure(stockfish, enabled=False):
    base_configure(stockfish)
    import fow_bounded
    import fow_rust
    from fow_chess.engine_profile import PROFILES
    assert fow_rust.research_allocator() == 'system'
    fow_bounded.ENABLE_COALESCED_KLUSS = True
    original = PROFILES['v1.6']
    assert original.gadget_opening_plies == 14, 'Expected frozen shipped profile'
    if enabled:
        variant = replace(original, gadget_opening_plies=0)
        changed = {k for k, v in asdict(original).items() if asdict(variant)[k] != v}
        assert changed == {'gadget_opening_plies'}
        PROFILES['v1.6'] = variant
    return {'enabled': enabled, 'profileDelta': {'gadget_opening_plies': [14, 0]} if enabled else {}}
