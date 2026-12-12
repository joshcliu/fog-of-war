"""Default-off wrapper around the exact combined correctness release."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--elastic-reserve', action='store_true')
    args, rest = parser.parse_known_args()
    if args.elastic_reserve:
        required = ('--catastrophe-shortcircuit', '--idle-belief-budget', '--seed-once')
        if not all(flag in rest for flag in required):
            raise ValueError('Elastic reserve requires the frozen combined parent')
        from benchmarks.misty_catastrophe_shortcircuit import policy
        from benchmarks.misty_elastic_reserve.policy import Controller
        policy.Controller = Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv = [combined_adapter.__file__, *rest]
    combined_adapter.main()


if __name__ == '__main__':
    main()
