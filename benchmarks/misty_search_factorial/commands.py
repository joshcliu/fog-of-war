"""Explicit, independently switchable arms; B/R/RS retain their frozen entries."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARMS = ('B', 'R', 'S', 'RS')
FLAGS = ('--bounded', '--king-guard', '--deadline-contract',
         '--coalesced-kluss', '--resolve-throughout')


def command(parent, refinement, arm, seed, metrics, *, disabled_wrapper=False):
    if arm not in ARMS or (disabled_wrapper and arm != 'B'):
        raise ValueError('Invalid factorial arm')
    manifest = refinement if 'R' in arm else parent
    entry = {'B': 'misty_resolve_throughout/adapter.py',
             'R': 'misty_tree_refinement/adapter.py',
             'S': 'misty_search_factorial/soft_only.py',
             'RS': 'misty_soft_selection/adapter.py'}[arm]
    if disabled_wrapper:
        entry = 'misty_search_factorial/soft_only.py'
    flags = list(FLAGS)
    if 'R' in arm:
        flags += ['--tree-refinement', '--source', refinement['source']]
    if 'S' in arm:
        flags += ['--soft-neighborhood']
    return [manifest['python'], str(ROOT / 'benchmarks' / entry), *flags,
            '--seed', str(seed), '--stockfish', manifest['stockfish'],
            '--metrics', str(metrics)]


def configure_arm(parent, refinement, arm):
    """Diagnostic equivalent of the production entries, in a fresh process."""
    if arm not in ARMS:
        raise ValueError('Invalid factorial arm')
    if 'R' in arm:
        from benchmarks.misty_tree_refinement.configuration import configure
        configure(refinement['stockfish'], refinement['source'],
                  enabled=True, resolve_throughout=True)
    else:
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(parent['stockfish'], enabled=True)
    from benchmarks.misty_deadline_contract.adapter import Controller
    from benchmarks.misty_soft_selection.adapter import SoftController
    return SoftController if 'S' in arm else Controller
