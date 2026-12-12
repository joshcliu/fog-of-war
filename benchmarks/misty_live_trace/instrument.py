"""Read-only timing instrumentation around the frozen V5 runtime.

Instrumentation changes wall-clock work and therefore timed choices. These
games are diagnostic, never a strength screen or a replacement for old games.
"""
from functools import wraps
import faulthandler
import json
import os
from pathlib import Path
import resource
import time


def scheduling_sample(controller=None):
    usage = resource.getrusage(resource.RUSAGE_SELF)
    sched = [int(x) for x in Path('/proc/self/schedstat').read_text().split()]
    sample = dict(wall=time.monotonic(), cpu=time.process_time(), threadCpu=time.thread_time(),
                  runtimeNs=sched[0], runqueueNs=sched[1], slices=sched[2],
                  minorFaults=usage.ru_minflt, majorFaults=usage.ru_majflt,
                  voluntarySwitches=usage.ru_nvcsw, involuntarySwitches=usage.ru_nivcsw)
    if controller is not None:
        pid = controller.strategy._engine._stockfish._engine.p.pid
        sample['stockfishPid'] = pid
        try:
            text = Path(f'/proc/{pid}/stat').read_text()
            fields = text[text.rfind(')')+2:].split()
            sample['stockfishCpu'] = (int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK')
        except FileNotFoundError:
            sample['stockfishCpu'] = None
    return sample


class Tracer:
    def __init__(self, output=None, stacks=None):
        self.output = output.open('x') if output else None
        self.stacks = stacks.open('x') if stacks else None
        self.stats = {}
        self.slow = []

    def timed(self, fn, name):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            import fow_bounded as runtime
            wall, cpu = time.monotonic(), time.process_time()
            error = None
            try:
                return fn(*args, **kwargs)
            except BaseException as exc:
                error = type(exc).__name__ + ': ' + str(exc)
                raise
            finally:
                elapsed, cpu_elapsed = time.monotonic()-wall, time.process_time()-cpu
                row = self.stats.setdefault(name, dict(calls=0, wallTotal=0., cpuTotal=0.,
                                                     maxWall=0., cpuAtMaxWall=0., errors=0))
                row['calls'] += 1
                row['wallTotal'] += elapsed
                row['cpuTotal'] += cpu_elapsed
                row['errors'] += error is not None
                if elapsed > row['maxWall']:
                    row['maxWall'], row['cpuAtMaxWall'] = elapsed, cpu_elapsed
                if (elapsed >= .01 or error) and len(self.slow) < 256:
                    end = runtime.limit()
                    self.slow.append(dict(name=name, seconds=elapsed, cpuSeconds=cpu_elapsed,
                        error=error, phase=runtime.CURRENT.phase if runtime.CURRENT else None,
                        remaining=end-time.monotonic() if end is not None else None))
        return wrapped

    def install(self):
        import fow_bounded as runtime
        import fow_chess.engine_v2 as engine
        import fow_chess.cfr.gt_cfr as gt
        from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval, _FaithfulUCIClient
        from benchmarks.misty_uci.adapter import Controller, LedgerEnumerator
        for cls, methods in (
            (StockfishLeafEval, ('_spawn_engine', '_restart_engine', 'evaluate', 'evaluate_children')),
            (_FaithfulUCIClient, ('_wait', '_go_read', 'close')),
            (runtime.DeadlineReader, ('__next__', 'prepare_request')),
            (engine.EngineV2, ('choose_move', '_commit_material_check', '_catastrophe_prune', '_prefer_immediate_royal_capture')),
            (engine.EngineV2Strategy, ('pick_move',)),
            (LedgerEnumerator, ('advance', 'sample_root_fens')),
            (Controller, ('accept',)),
        ):
            for method in methods:
                setattr(cls, method, self.timed(getattr(cls, method), cls.__name__+'.'+method))
        for name in ('_rust_expand_and_seed', '_apply_resolve_gadget', '_apply_defensive_danger', '_max_opponent_material_gain'):
            setattr(gt, name, self.timed(getattr(gt, name), 'python.'+name))
        for name in ('solve_multiroot_rust_tree', 'purify_strategy', 'sample_roots_from_P'):
            setattr(engine, name, self.timed(getattr(engine, name), name))
        previous_getattr = runtime.EqProxy.__getattr__
        tracer = self

        def proxy_getattr(proxy, name):
            attr = previous_getattr(proxy, name)
            return tracer.timed(attr, 'native.'+name) if callable(attr) else attr

        runtime.EqProxy.__getattr__ = proxy_getattr
        previous_play = Controller.play

        def play(controller, observations, clock, increment, *args, **kwargs):
            tracer.stats.clear()
            tracer.slow.clear()
            before = scheduling_sample(controller)
            if tracer.stacks:
                tracer.stacks.write(json.dumps(dict(beforePly=controller.history.ply, clock=clock,
                    wall=before['wall'], budget=runtime.budget(clock, increment)))+'\n')
                tracer.stacks.flush()
                faulthandler.dump_traceback_later(max(.05, runtime.budget(clock, increment)+.1),
                    repeat=True, file=tracer.stacks, exit=False)
            try:
                move, row = previous_play(controller, observations, clock, increment, *args, **kwargs)
            finally:
                if tracer.stacks:
                    faulthandler.cancel_dump_traceback_later()
            after = scheduling_sample(controller)
            delta = {k:after[k]-before[k] for k in before if k not in ('stockfishPid', 'stockfishCpu')}
            delta['stockfishCpu'] = (after['stockfishCpu']-before['stockfishCpu']
                if after['stockfishPid']==before['stockfishPid'] and
                after['stockfishCpu'] is not None and before['stockfishCpu'] is not None else None)
            trace = dict(ply=row.get('ply'), timing=tracer.stats.copy(), slow=tracer.slow.copy(),
                         resources=delta, evaluatorPid=after['stockfishPid'], strengthEvidence=False)
            row['diagnosticResources'] = delta
            if tracer.output:
                tracer.output.write(json.dumps(trace)+'\n')
                tracer.output.flush()
            return move, row

        Controller.play = play

    def close(self):
        faulthandler.cancel_dump_traceback_later()
        for stream in (self.output, self.stacks):
            if stream:
                stream.close()
