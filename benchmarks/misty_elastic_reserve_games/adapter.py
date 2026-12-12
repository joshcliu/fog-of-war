"""Both-arm evidence wrapper; delegates every playing decision unchanged."""
from functools import wraps
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def with_native_counter(play):
    @wraps(play)
    def recorded(self, *args, **kwargs):
        move, row = play(self, *args, **kwargs)
        # Read only a cumulative Python counter after the completed decision.
        # Do not repair/reset an engine or change a returned move here.
        row['nativeAudit'] = dict(
            stockfishFallbacks=self.strategy._engine._stockfish.fallback_count)
        return move, row
    return recorded


def main():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    from benchmarks.misty_elastic_reserve import adapter
    controller_class = policy.Controller
    original = controller_class.play
    controller_class.play = with_native_counter(original)
    try:
        adapter.main()
    finally:
        # The feature adapter may rebind policy.Controller to its subclass.
        # Restore the exact class that was wrapped, not that rebound name.
        controller_class.play = original


if __name__ == '__main__':
    main()
