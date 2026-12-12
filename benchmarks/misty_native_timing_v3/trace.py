"""Read-only V7 private replay: separate compute, scheduling and GC latency.

Instrumentation perturbs time-limited work. Never pool this with strength games.
The original private actions advance history; diagnostic moves are only checked.
"""
import argparse
import faulthandler
from functools import wraps
import gc
import json
from pathlib import Path
import resource
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_deadline_contract.adapter import configure, Controller


def sample():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    sched = [int(x) for x in Path('/proc/self/schedstat').read_text().split()]
    return dict(wall=time.monotonic(), cpu=time.process_time(), threadCpu=time.thread_time(),
                userCpu=usage.ru_utime, systemCpu=usage.ru_stime,
                runtimeNs=sched[0], runqueueNs=sched[1], contextSlices=sched[2],
                minorFaults=usage.ru_minflt, majorFaults=usage.ru_majflt,
                voluntarySwitches=usage.ru_nvcsw, involuntarySwitches=usage.ru_nivcsw)


def delta(before, after):
    return {key: after[key]-before[key] for key in before}


class Tracer:
    def __init__(self):
        self.stats = {}
        self.slow = []
        self.gc_events = []
        self.gc_start = None

    def native_snapshot(self):
        import fow_rust
        meters, events, dropped = fow_rust.native_timing_drain()
        return dict(meters={n:dict(calls=c, totalNs=t, maxNs=m) for n,c,t,m in meters}, slow=events, dropped=dropped)

    def clear(self):
        self.native_snapshot()
        import fow_rust
        fow_rust.native_timing_enable(True)
        self.stats.clear()
        self.slow.clear()
        self.gc_events.clear()

    def timed(self, fn, name, detailed=False):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            before = sample() if detailed else dict(wall=time.monotonic(), cpu=time.process_time())
            error = None
            try:
                return fn(*args, **kwargs)
            except BaseException as exc:
                error = type(exc).__name__ + ': ' + str(exc)
                raise
            finally:
                after = sample() if detailed else dict(wall=time.monotonic(), cpu=time.process_time())
                change = delta(before, after)
                row = self.stats.setdefault(name, dict(calls=0, wallTotal=0., cpuTotal=0., maxWall=0., cpuAtMaxWall=0., errors=0))
                row['calls'] += 1
                row['wallTotal'] += change['wall']
                row['cpuTotal'] += change['cpu']
                row['errors'] += error is not None
                if change['wall'] > row['maxWall']:
                    row['maxWall'] = change['wall']
                    row['cpuAtMaxWall'] = change['cpu']
                    row['resourcesAtMaxWall'] = change
                if change['wall'] >= .01 or error:
                    if len(self.slow) < 512:
                        self.slow.append(dict(name=name, startWall=before['wall'], resources=change, error=error))
        return wrapped

    def gc_callback(self, phase, info):
        if phase == 'start':
            self.gc_start = (time.monotonic(), time.process_time())
        elif self.gc_start is not None:
            wall, cpu = self.gc_start
            self.gc_events.append(dict(generation=info['generation'], startWall=wall,
                seconds=time.monotonic()-wall, cpuSeconds=time.process_time()-cpu,
                collected=info['collected'], uncollectable=info['uncollectable']))
            self.gc_start = None

    def install(self, controller):
        import fow_bounded as runtime
        import fow_rust
        runtime.ENABLE_COALESCED_KLUSS = True
        fow_rust.native_timing_enable(True)
        import fow_chess.engine_v2 as engine
        from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval, _FaithfulUCIClient
        tracer = self
        native = controller.enum.native

        class NativeProxy:
            def __getattr__(self, name):
                attr = getattr(native, name)
                if name in ('advance', 'append', 'get_by_index'):
                    return tracer.timed(attr, 'belief.native.'+name, detailed=True)
                return attr

        controller.enum.native = NativeProxy()
        for cls, names in (
            (StockfishLeafEval, ('evaluate', 'evaluate_children', '_restart_engine')),
            (_FaithfulUCIClient, ('_wait', '_go_read')),
            (engine.EngineV2, ('choose_move', '_commit_material_check', '_catastrophe_prune', '_prefer_immediate_royal_capture')),
        ):
            for name in names:
                setattr(cls, name, self.timed(getattr(cls, name), cls.__name__+'.'+name))
        for name in ('prepare_king_guard', 'finish_king_guard', 'retained_move'):
            original = getattr(runtime, name)
            replacement = self.timed(original, 'runtime.'+name, detailed=True)
            setattr(runtime, name, replacement)
            if getattr(engine, name, None) is original:
                setattr(engine, name, replacement)
        fow_rust.king_risk_counts = self.timed(fow_rust.king_risk_counts, 'native.king_risk_counts', detailed=True)
        for name in ('solve_multiroot_rust_tree', 'purify_strategy', 'sample_roots_from_P'):
            setattr(engine, name, self.timed(getattr(engine, name), name, detailed=True))
        previous = runtime.EqProxy.__getattr__

        def proxy_getattr(proxy, name):
            attr = previous(proxy, name)
            return tracer.timed(attr, 'search.native.'+name) if callable(attr) else attr

        runtime.EqProxy.__getattr__ = proxy_getattr
        gc.callbacks.append(self.gc_callback)


def fixtures(output):
    """Check the actual tracing path before using it to explain a stall."""
    tracer = Tracer()
    tracer.timed(lambda: time.sleep(.03), 'controlled_wait', detailed=True)()
    wait = tracer.stats['controlled_wait']
    assert wait['maxWall'] >= .025 and wait['cpuAtMaxWall'] < wait['maxWall']*.5
    def cpu_work():
        end = time.process_time()+.02
        while time.process_time() < end:
            pass
    tracer.timed(cpu_work, 'controlled_cpu', detailed=True)()
    assert tracer.stats['controlled_cpu']['cpuAtMaxWall'] >= .018
    def failure():
        raise ValueError('expected tracing fixture')
    try:
        tracer.timed(failure, 'controlled_error')()
    except ValueError:
        pass
    else:
        raise AssertionError('tracer swallowed exception')
    assert tracer.stats['controlled_error']['errors'] == 1
    gc.callbacks.append(tracer.gc_callback)
    try:
        gc.collect()
    finally:
        gc.callbacks.remove(tracer.gc_callback)
    assert tracer.gc_events
    output.write_text(json.dumps(dict(passed=True, stats=tracer.stats, gc=tracer.gc_events), indent=2)+'\n')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--case', type=Path)
    p.add_argument('--seed', type=int)
    p.add_argument('--stockfish')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', action='store_true')
    a = p.parse_args()
    if a.fixtures:
        fixtures(a.output)
        return
    configure(a.stockfish)
    import chess
    import fow_bounded as runtime
    case = json.loads(a.case.read_text())
    a.output.mkdir(parents=True, exist_ok=False)
    tracer = Tracer()
    c = Controller(case['side'] == 'white', a.seed)
    tracer.install(c)
    pending, rows = [], []
    try:
        with (a.output/'late-stacks.log').open('x') as stacks, (a.output/'decisions.jsonl').open('x') as decisions:
            for event_index, event in enumerate(case['events']):
                if event['kind'] == 'own':
                    c.own = chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:
                    continue
                tracer.clear()
                before = sample()
                stacks.write(json.dumps(dict(event=event_index, clock=event['clock']))+'\n')
                stacks.flush()
                faulthandler.dump_traceback_later(max(.05, runtime.budget(event['clock'], case['increment'])+.1),
                    repeat=True, file=stacks, exit=False)
                try:
                    move, row = c.play(pending, event['clock'], case['increment'])
                finally:
                    faulthandler.cancel_dump_traceback_later()
                pending.clear()
                assert move in c.history.legal_moves(), 'diagnostic decision outside private legal set'
                row.update(timing=tracer.stats.copy(), slow=tracer.slow.copy(), gc=tracer.gc_events.copy(),
                    resources=delta(before, sample()), nativeTiming=tracer.native_snapshot(), strengthEvidence=False)
                rows.append(row)
                decisions.write(json.dumps(row)+'\n')
                decisions.flush()
        summary = dict(id=case['id'], seed=a.seed, decisions=len(rows),
            emergencies=sum(x['source']=='emergency' for x in rows),
            overshoots=[x['ply'] for x in rows if x['decisionSeconds']>x['budgetSeconds']+.1],
            noSupport=sum(x['currentWorlds']==0 for x in rows),
            maxVAS=max(x['virtualBytes'] for x in rows),
            slowPhases=sorted([dict(ply=x['ply'], **s) for x in rows for s in x['slow']],
                key=lambda x:x['resources']['wall'], reverse=True)[:30], strengthEvidence=False)
        (a.output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    finally:
        faulthandler.cancel_dump_traceback_later()
        gc.callbacks.remove(tracer.gc_callback)
        c.close()


if __name__ == '__main__':
    main()
