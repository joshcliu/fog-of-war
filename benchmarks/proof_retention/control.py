"""Matched-clock proof sharing; both arms retain completed histories.

The sampled cloud is never added to exact probability mass. Its unfinished
members remain stored, but only members at the current endpoint enter readout.
"""
import time
from benchmarks.persistent_bridge.control import Accumulator
from benchmarks.endpoint_first.control import serve, memory
from benchmarks.carried_histories.native import project


def update(n, sampler, bank, events, endpoint, start, allowance, plan):
    for event in events:
        n.append(**event)
    deadline = start + allowance * (1 - plan['readoutReserveFraction'])
    exact_deadline = start + allowance * (1 - plan['readoutReserveFraction']) * plan['exactFraction']
    service = serve(n, exact_deadline, True, plan['serviceMemoryBytes'], plan['sliceSeconds'], 5)
    complete = not n.pending()
    if complete:
        n.compact()
    fresh = []; carried = []; accumulator = Accumulator()
    before = bank.state() if bank else None
    sampler_before = sampler.state()
    peak = service['memoryPeak'].copy(); last_memory = 0.; calls = 0; carry_calls = 0; overrun = 0.
    stop = 'exact_complete' if complete else 'deadline'
    # O(number of particles) state/snapshot calls occur at boundaries only.
    # advance() stops after one publication or its clock slice, retaining cursors.
    bank_pending = bool(before and before['pending'])
    next_id = before['trials'] if before else 0
    while time.monotonic() < deadline and (bank_pending or not complete):
        now = time.monotonic()
        if now - last_memory >= plan['sliceSeconds']:
            used = memory(); peak = {k:max(peak[k],used[k]) for k in peak}; last_memory = now
            if max(used.values()) >= plan['serviceMemoryBytes']:
                stop = 'memory_budget'; break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        requested = min(plan['sliceSeconds'], remaining); began = time.monotonic()
        if bank_pending:
            work = bank.advance(requested); carry_calls += 1
            elapsed = time.monotonic() - began
            record = bank.take()
            if record is not None:
                carried.append(record)
            elif work == 0 or elapsed < requested * .5:
                # Recheck only when service appears drained, not per publication.
                bank_pending = bool(bank.state()['pending'])
            if not bank_pending:
                bank.compact()  # releases rejected tombstones, never live paths
        else:
            sampler.advance(requested); calls += 1
            elapsed = time.monotonic() - began
            record = sampler.take()
            if record is None and sampler.state()['exhausted']:
                raise RuntimeError('all proposal sources certified impossible on an ongoing private history')
            if record is not None:
                accumulator.add(record, endpoint)
                if bank:
                    assert bank.add(record), 'capacity refused: keep record in failure evidence, no retry'
                    record['bankId'] = next_id; next_id += 1
                fresh.append(record)
        overrun = max(overrun, max(0., elapsed-requested))
    began = time.monotonic()
    bank_rows = bank.snapshot() if bank else []
    bank_after = bank.state() if bank else None
    cloud = project(bank_rows, endpoint, bank_after['trials']) if bank else None
    if complete:
        boards = n.projection(); source = 'exact'
    elif bank and cloud['boards']:
        boards = cloud['boards']; source = 'bank'
    elif not bank and accumulator.positive:
        boards = accumulator.mass; source = 'samples'
    else:
        boards = n.projection(); source = 'partial_exact'
    readout = time.monotonic()-began
    stats=n.stats(); bounds=n.bounds(); depths=n.depths(); frontier=n.frontier_stats()
    used=memory(); peak={k:max(peak[k],used[k]) for k in peak}
    result=dict(allowance=allowance,complete=complete,pending=n.pending(),stats=stats,
        bounds=bounds,depths=depths,frontier=frontier,service=service,source=source,
        sampling=accumulator.stats(),sampleStop=stop,sampleCalls=calls,carryCalls=carry_calls,
        maxAtomicOverrunSeconds=overrun,beforeSampler=sampler_before,afterSampler=sampler.state(),
        beforeBank=before,afterBank=bank_after,cloud={k:v for k,v in cloud.items() if k!='boards'} if cloud else None,
        carried=len(carried),memoryPeak=peak,readoutSeconds=readout,seconds=time.monotonic()-start)
    if complete and not boards:
        raise RuntimeError('completed private belief is contradictory')
    return boards, dict(fresh=fresh,carried=carried,bank=bank_rows), result
