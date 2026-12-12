"""Mac wire entry; diagnostic metadata does not alter decision semantics."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    assert sys.platform == 'darwin'
    enabled = '--seeded-transfer' in sys.argv
    from benchmarks.misty_transfer_order import adapter
    from benchmarks.misty_idle_budget import adapter as idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    original_main = idle.main

    def instrumented_main():
        from benchmarks.misty_idle_budget import policy
        original_constructor = policy.Controller

        def constructor(*args, **kwargs):
            controller = original_constructor(*args, **kwargs)
            assert os.environ['FOW_EQ_SEED_ONCE'] == os.environ['FOW_EQ_CF_REACH'] == '1'
            assert os.environ.get('FOW_EQ_EXPANSION_STATS') != '1'
            assert controller.strategy._i_sample_size == 32
            native_stats = getattr(controller.enum.native, 'transfer_order_stats', lambda: (False, 0))
            assert native_stats()[0] == enabled
            original_play = controller.play

            def play(*a, **kw):
                before = native_stats()[1]
                move, row = original_play(*a, **kw)
                after = native_stats()[1]
                row['seededTransfer'] = dict(enabled=enabled, reorderedBefore=before,
                    reorderedAfter=after, reorderedThisTurn=after-before)
                return move, row

            controller.play = play
            return controller

        policy.Controller = constructor
        original_main()

    idle.main = instrumented_main
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__':
    main()
