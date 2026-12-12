"""The same opt-in guard on the frozen combined release; no native changes."""
import argparse
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--catastrophe-shortcircuit', action='store_true')
    args, rest = parser.parse_known_args()
    if args.catastrophe_shortcircuit:
        from benchmarks.misty_catastrophe_shortcircuit.adapter import REQUIRED
        if not all(flag in rest for flag in (*REQUIRED, '--seed-once', '--correctness-plan')):
            raise ValueError('Shortcut release study requires the complete combined parent')
        arm = rest[rest.index('--correctness-arm')+1:][:1] if '--correctness-arm' in rest else []
        if arm != ['combined']:
            raise ValueError('Shortcut release study requires the combined arm')
        from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
        from benchmarks.misty_idle_budget import policy
        # The downstream adapter reads this constructor after it has selected
        # the pinned native/source paths and installed its configuration hook.
        # The new method binds only after construction, never on the class.
        policy.Controller = partial(Controller, catastrophe_shortcircuit=True)
    from benchmarks.misty_seed_once import adapter
    sys.argv = [adapter.__file__, *rest]
    adapter.main()


if __name__ == '__main__':
    main()
