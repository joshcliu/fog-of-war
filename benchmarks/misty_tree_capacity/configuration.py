"""One explicit capacity change on the frozen deeper/refinement overlay."""
from benchmarks.misty_deep_refinement.configuration import configure as base


def configure(stockfish, source, *, deep=False, large=False):
    if large and not deep:
        raise ValueError('The large-tree candidate requires deeper refinement')
    result = base(stockfish, source, descendants=deep, refinement=deep)
    import fow_bounded as runtime
    assert runtime.MAX_TREE_NODES == 8192
    if large:
        runtime.MAX_TREE_NODES = 32768
    return dict(base=result, large=large, treeCap=runtime.MAX_TREE_NODES)
