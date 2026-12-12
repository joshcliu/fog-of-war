"""Live tracing around frozen V7; does not modify its decision policy."""
import argparse
import faulthandler
import gc
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_native_timing_v2.trace import Tracer, sample, delta


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--stacks', type=Path, required=True)
    parser.add_argument('--stockfish', required=True)
    args, rest = parser.parse_known_args()
    from benchmarks.misty_deadline_contract import adapter as frozen
    frozen.configure(args.stockfish)
    import fow_bounded as runtime
    tracer = Tracer()
    original_init = frozen.Controller.__init__
    original_play = frozen.Controller.play
    installed = False
    with args.trace.open('x') as output, args.stacks.open('x') as stacks:
        def initialize(controller, *a, **kw):
            nonlocal installed
            original_init(controller, *a, **kw)
            tracer.install(controller)
            installed = True

        def play(controller, observations, clock, increment, *a, **kw):
            tracer.clear()
            before = sample()
            stacks.write(json.dumps(dict(beforePly=controller.history.ply, clock=clock,
                budget=runtime.budget(clock, increment), wall=before['wall']))+'\n')
            stacks.flush()
            faulthandler.dump_traceback_later(max(.05, runtime.budget(clock, increment)+.1),
                repeat=True, file=stacks, exit=False)
            try:
                move, row = original_play(controller, observations, clock, increment, *a, **kw)
            finally:
                faulthandler.cancel_dump_traceback_later()
            resources = delta(before, sample())
            row['diagnosticResources'] = resources
            output.write(json.dumps(dict(ply=row.get('ply'), resources=resources,
                timing=tracer.stats.copy(), slow=tracer.slow.copy(), gc=tracer.gc_events.copy(),
                nativeTiming=tracer.native_snapshot(), strengthEvidence=False))+'\n')
            output.flush()
            return move, row

        frozen.Controller.__init__ = initialize
        frozen.Controller.play = play
        sys.argv = [str(ROOT/'benchmarks/misty_deadline_contract/adapter.py'), *rest,
                    '--stockfish', args.stockfish]
        try:
            frozen.main()
        finally:
            faulthandler.cancel_dump_traceback_later()
            if installed:
                gc.callbacks.remove(tracer.gc_callback)


if __name__ == '__main__':
    main()
