"""Explicit activation and import-origin checks for the isolated Python overlay."""
from pathlib import Path
import sys
from benchmarks.misty_deadline_contract.adapter import configure as base_configure


def configure(stockfish, source, *, enabled=False, resolve_throughout=False):
    if any(name in sys.modules for name in ('fow_bounded', 'fow_chess', 'fow_rust')):
        raise RuntimeError('Configure before importing any engine modules')
    base_configure(stockfish)
    source = Path(source).resolve()
    sys.path.insert(0, str(source / 'src'))
    import fow_bounded
    import fow_chess.cfr.gt_cfr as solver
    import fow_rust
    assert Path(fow_bounded.__file__).resolve() == source / 'src/fow_bounded.py'
    assert Path(solver.__file__).resolve() == source / 'src/fow_chess/cfr/gt_cfr.py'
    assert fow_rust.research_allocator() == 'system'
    fow_bounded.ENABLE_COALESCED_KLUSS = True
    if enabled:
        assert hasattr(fow_bounded, 'ENABLE_TREE_REFINEMENT'), 'Unpatched overlay'
        fow_bounded.ENABLE_TREE_REFINEMENT = True
    else:
        assert not getattr(fow_bounded, 'ENABLE_TREE_REFINEMENT', False)
    if resolve_throughout:
        from dataclasses import replace
        from fow_chess.engine_profile import PROFILES
        assert PROFILES['v1.6'].gadget_opening_plies == 14
        PROFILES['v1.6'] = replace(PROFILES['v1.6'], gadget_opening_plies=0)
    return dict(enabled=enabled, resolveThroughout=resolve_throughout,
                source=str(source), treeCap=fow_bounded.MAX_TREE_NODES)
