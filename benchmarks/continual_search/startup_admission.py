"""Bound simultaneous bot construction without changing any bot deadline.

The queue precedes referee.Bot.__init__, hence precedes process creation and
the official initialization timer. The normal referee freezes a ready bot
before this slot is released. Playing games remain concurrent.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import time


def emit(path, event):
    with Path(path).open('a') as f:
        f.write(json.dumps(event)+'\n'); f.flush()


@contextmanager
def startup_slot(directory, count, log, label, timeout=300.):
    started = time.monotonic()
    emit(log, dict(event='queued', label=label, pid=os.getpid(), at=started))
    files = [open(Path(directory)/str(i), 'r+b') for i in range(count)]
    acquired = None
    try:
        while acquired is None:
            for i, f in enumerate(files):
                try:
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                acquired = i
                break
            if acquired is None:
                if time.monotonic()-started >= timeout:
                    raise TimeoutError('Research startup queue exceeded its wall budget')
                time.sleep(.025)
        entered = time.monotonic()
        emit(log, dict(event='acquired', label=label, pid=os.getpid(), slot=acquired,
                       at=entered, queueSeconds=entered-started))
        error = None
        try:
            yield
        except BaseException as exc:
            error = repr(exc)
            raise
        finally:
            emit(log, dict(event='released', label=label, pid=os.getpid(), slot=acquired,
                           at=time.monotonic(), error=error))
            fcntl.flock(files[acquired].fileno(), fcntl.LOCK_UN)
    finally:
        for f in files:
            f.close()


def limited_bot(parent, directory, count, log, timeout=300.):
    class Limited(parent):
        def __init__(self, argv, side, *args, **kwargs):
            with startup_slot(directory, count, log, 'white' if side else 'black', timeout):
                super().__init__(argv, side, *args, **kwargs)
    return Limited


def audit(logs, count):
    intervals = []; events = []
    for path in logs:
        rows = [json.loads(s) for s in Path(path).read_text().splitlines()]
        groups = {}
        for r in rows:
            groups.setdefault((r['pid'], r['label']), []).append(r)
        for group in groups.values():
            assert [r['event'] for r in group] == ['queued', 'acquired', 'released']
            queued, start, end = group
            assert queued['at'] <= start['at'] <= end['at'] and 0 <= start['slot'] < count
            assert start['slot'] == end['slot']
            intervals.append(dict(pid=start['pid'], label=start['label'], slot=start['slot'],
                begin=start['at'], end=end['at'], queueSeconds=start['queueSeconds'], error=end['error']))
            events.extend([(start['at'], 1), (end['at'], -1)])
    active = peak = 0
    for _, delta in sorted(events):
        active += delta; peak = max(peak, active)
        assert 0 <= active <= count
    assert active == 0
    for slot in range(count):
        spans = sorted((r['begin'], r['end']) for r in intervals if r['slot']==slot)
        assert all(left[1] <= right[0] for left, right in zip(spans, spans[1:]))
    return dict(passed=True, initializations=len(intervals), maximumConcurrentStartup=peak,
                maximumQueueSeconds=max((r['queueSeconds'] for r in intervals), default=0), intervals=intervals)


def _probe(directory, index, barrier, held):
    class Dummy:
        def __init__(self, argv, side, *args, **kwargs):
            held.wait(timeout=10)
            time.sleep(.06)
            if index == 0:
                raise ValueError('intentional startup failure')
    cls = limited_bot(Dummy, directory, 2, Path(directory)/f'{index}.jsonl', 10.)
    barrier.wait(timeout=10)
    try:
        cls([], True)
    except ValueError as exc:
        assert index == 0 and str(exc)=='intentional startup failure'
    else:
        assert index != 0


def contracts(directory):
    import multiprocessing
    directory = Path(directory); directory.mkdir(exist_ok=False)
    for i in range(2):
        (directory/str(i)).touch(exist_ok=False)
    ctx = multiprocessing.get_context('fork'); barrier = ctx.Barrier(8); held = ctx.Barrier(2)
    processes = [ctx.Process(target=_probe, args=(directory, i, barrier, held)) for i in range(8)]
    for p in processes:
        p.start()
    try:
        for p in processes:
            p.join(timeout=15)
        assert all(p.exitcode == 0 for p in processes)
    finally:
        for p in processes:
            if p.is_alive():
                p.kill(); p.join()
    result = audit(sorted(directory.glob('*.jsonl')), 2)
    assert result['initializations']==8 and result['maximumConcurrentStartup']==2
    assert sum(r['error'] is not None for r in result['intervals'])==1
    result['failureReleasesSlot'] = True
    return result
