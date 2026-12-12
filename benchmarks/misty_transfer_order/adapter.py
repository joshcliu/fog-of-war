"""Opt-in seeded belief transfer on the frozen combined/Idle Budget parent."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--seeded-transfer', action='store_true')
    args, rest = parser.parse_known_args()
    if args.seeded_transfer:
        required = ('--seed-once', '--correctness-plan', '--correctness-arm',
                    '--catastrophe-shortcircuit', '--bounded', '--king-guard',
                    '--deadline-contract', '--coalesced-kluss',
                    '--resolve-throughout', '--idle-belief-budget')
        if not all(flag in rest for flag in required):
            raise ValueError('Seeded transfer requires the complete combined parent')
        if rest[rest.index('--correctness-arm')+1:][:1] != ['combined']:
            raise ValueError('Seeded transfer requires combined correctness')
        from benchmarks.misty_catastrophe_shortcircuit import policy
        parent = policy.Controller

        class Controller(parent):
            def __init__(self, *positional, **keywords):
                super().__init__(*positional, **keywords)
                assert not self.enum.events and self.strategy._i_sample_size == 32
                self.enum.native.enable_seeded_transfer()
                assert self.enum.native.transfer_order_stats() == (True, 0)

        policy.Controller = Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv = [combined_adapter.__file__, *rest]
    combined_adapter.main()


if __name__ == '__main__':
    main()
