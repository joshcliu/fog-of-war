"""Opt-in uniform 128-root search on the unchanged combined parent."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--search-roots128', action='store_true')
    args, rest = parser.parse_known_args()
    if args.search_roots128:
        required = ('--seed-once', '--correctness-plan', '--correctness-arm',
                    '--catastrophe-shortcircuit', '--bounded', '--king-guard',
                    '--deadline-contract', '--coalesced-kluss',
                    '--resolve-throughout', '--idle-belief-budget')
        if not all(flag in rest for flag in required):
            raise ValueError('128 roots requires the registered combined parent')
        if rest[rest.index('--correctness-arm')+1:][:1] != ['combined']:
            raise ValueError('128 roots requires combined correctness')
        from benchmarks.misty_catastrophe_shortcircuit import policy
        parent = policy.Controller

        class Controller(parent):
            def __init__(self, *positional, **keywords):
                super().__init__(*positional, **keywords)
                assert self.strategy._i_sample_size == 32
                self.strategy._i_sample_size = 128

        # The downstream combined adapter resolves this constructor once.
        # Only the new instance's root count changes; no frozen source edit.
        policy.Controller = Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv = [combined_adapter.__file__, *rest]
    combined_adapter.main()


if __name__ == '__main__':
    main()
