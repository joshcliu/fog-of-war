"""Mac-only wire wrapper; exact adapter plus read-only per-turn diagnostics."""
from pathlib import Path
import os
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    assert sys.platform=='darwin'
    enabled='--expansion-statistics' in sys.argv
    from benchmarks.misty_expansion_counters import adapter
    from benchmarks.misty_idle_budget import adapter as idle
    from benchmarks.misty_hidden_captor.integration import portable_read
    original_main=idle.main
    def instrumented_main():
        from benchmarks.misty_idle_budget import policy
        original_constructor=policy.Controller
        def constructor(*args,**kwargs):
            c=original_constructor(*args,**kwargs)
            assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
            assert (os.environ.get('FOW_EQ_EXPANSION_STATS')=='1')==enabled
            import fow_bounded as runtime
            original_play=c.play
            def play(*a,**kw):
                captured=[];wrap=runtime.wrap_eq
                def capture(e):
                    result=wrap(e)
                    captured.append(result.engine if isinstance(result,runtime.EqProxy) else result)
                    return result
                with patch.object(runtime,'wrap_eq',capture): move,row=original_play(*a,**kw)
                summaries=[e.expansion_statistics_summary() for e in captured] if enabled else []
                row['expansionStatistics']=dict(enabled=enabled,engines=summaries)
                return move,row
            c.play=play
            return c
        policy.Controller=constructor
        original_main()
    idle.main=instrumented_main
    with patch.object(Path,'read_text',portable_read):adapter.main()


if __name__=='__main__':main()
