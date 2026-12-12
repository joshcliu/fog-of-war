"""Registered authentic-private-history streaming versus cold reconstruction."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
import multiprocessing
import os
from pathlib import Path
import statistics
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read, save, sha
from benchmarks.history_particles.review import audit, truth_audit
from research.history_particles import Query, FowBoard, observation
from research.streaming_private_belief import StreamingBelief, endpoint_world
from research.private_rollouts import Rules, World, RolloutSearch, root_actions


def prefix(private, ply):
    return dict(side=private['side'], observations=private['observations'][:ply+1],
        ownMoves={p:m for p,m in private['ownMoves'].items() if int(p) <= ply}, liveEndpoint=True)


def semantic(sampler):
    return sampler.state, sampler.depth, sampler.particles, sampler.weights, sampler.rng.getstate()


def contracts(seed, library):
    board = FowBoard()
    moves = ['a2a3','a7a6','h2h3','h7h6']
    data = dict(side='white', observations=[observation(board, True)], ownMoves={}, liveEndpoint=True)
    for i, action in enumerate(moves, 1):
        if board.turn: data['ownMoves'][str(i)] = action
        board.push_uci(action)
        data['observations'].append(observation(board, True))
    initial = Query.from_private(prefix(data, 0))
    stream = StreamingBelief(initial, 32, seed, library=library)
    for ply in range(1, 5):
        query = Query.from_private(prefix(data, ply))
        stream.extend(query)
        while stream.state == 'running': stream.advance(30., 7)
        cold = StreamingBelief(query, 32, seed, library=library)
        cold.advance(30.)
        assert semantic(stream) == semantic(cold)
    assert stream.state == 'complete'
    rule = Rules(library)
    for history, _ in stream.histories():
        assert endpoint_world(query, history, rule) == World.from_history(query, history, rule)
    try: stream.extend(initial)
    except ValueError: pass
    else: raise AssertionError('Stream accepted backward time')
    pending = StreamingBelief(query, 32, seed, library=library)
    pending.advance(0.)
    assert pending.depth == 0 and not pending.histories()
    return dict(passed=True, prefixParity=True, sevenUnitInterruptionParity=True,
        endpointAdapterReplayParity=True, backwardTimeRejected=True, zeroDeadline=True)


def initialize(queue): os.sched_setaffinity(0, {queue.get()})


def rollouts(query, sampler, job, seed):
    started = time.monotonic()
    if not sampler.histories():
        return dict(available=False, reason=sampler.state, rounds=0, seconds=0.)
    rules = Rules(ROOT / job['library'])
    worlds, weights = [], []
    for history, weight in sampler.histories():
        worlds.append(endpoint_world(query, history, rules)); weights.append(weight)
    actions = root_actions(worlds[0])
    prepared = time.monotonic() - started
    search = RolloutSearch(worlds, weights, actions, 6, seed, rules)
    result = search.advance(128, max(0., job['searchSeconds'] - (time.monotonic() - started)))
    snap = search.snapshot()
    return dict(available=True, preparationSeconds=prepared, seconds=time.monotonic()-started,
        rootCount=len(worlds), actions=list(actions), horizon=6, snapshot=snap,
        rounds=snap['rounds'], rulesCalls=rules.calls, cacheHits=rules.hits)


def run_stream(job):
    out = ROOT / job['output']; out.mkdir(exist_ok=False)
    private = read(ROOT / job['private'])
    assert sha(ROOT / job['private']) == job['privateSha256']
    side = private['side'] == 'white'
    start = 0 if side else 1
    stream = StreamingBelief(Query.from_private(prefix(private, 0)), job['particles'], job['seed'], library=ROOT/job['library'])
    rows, work = [], []
    for ply in range(start, job['queries'][-1]+1, 2):
        view = prefix(private, ply); query = Query.from_private(view)
        began = time.monotonic(); stream.extend(query)
        stream.advance(max(0., job['beliefSeconds']-(time.monotonic()-began)))
        seconds = time.monotonic()-began
        assert seconds <= job['beliefSeconds']+.5
        work.append(dict(ply=ply, seconds=seconds, state=stream.state, completed=stream.depth,
                         transitions=stream.transitions, units=stream.work_units))
        if ply not in job['queries']: continue
        folder = out/f'ply-{ply:03d}'; folder.mkdir(); save(folder/'query.json', view)
        cold = StreamingBelief(query, job['particles'], job['seed'], library=ROOT/job['library'])
        began = time.monotonic(); cold.advance(job['beliefSeconds']); cold_seconds=time.monotonic()-began
        assert cold_seconds <= job['beliefSeconds']+.5
        if cold.state != 'running' and stream.state != 'running': assert semantic(stream) == semantic(cold)
        entry = dict(ply=ply, side=private['side'], runs={}, cpu=list(os.sched_getaffinity(0)))
        for name, sampler, elapsed in (('stream',stream,seconds), ('cold',cold,cold_seconds)):
            exported = sampler.export(); save(folder/(name+'-histories.json'), exported)
            search = rollouts(query, sampler, job, job['rolloutSeed']+ply)
            save(folder/(name+'-search.json'), search)
            assert search['seconds'] <= job['searchSeconds']+.5
            entry['runs'][name] = dict(state=sampler.state, completed=sampler.depth,
                beliefSeconds=elapsed, totalMaintainedSeconds=sum(w['seconds'] for w in work) if name=='stream' else elapsed,
                search=search)
        # All decisions and estimates sealed before reference checks.
        for name in ('stream','cold'):
            exported = read(folder/(name+'-histories.json'))
            entry['runs'][name]['audit'] = audit(view, exported)
        save(folder/'summary.json', entry); rows.append(entry)
    save(out/'work.json',work); save(out/'summary.json',rows)
    return dict(id=job['id'], queries=rows, totalUpdateSeconds=sum(w['seconds'] for w in work),
                totalUpdates=len(work), noRecovery=True)


def summarize(rows):
    checks, counts = {}, {}
    queries = [q for r in rows for q in r['queries']]
    for name in ('stream','cold'):
        group = [q['runs'][name] for q in queries]
        late = [q['runs'][name] for q in queries if q['ply'] >= 48]
        counts[name] = dict(queries=len(group), complete=sum(g['state']=='complete' for g in group),
            exhausted=sum(g['state']=='exhausted' for g in group), running=sum(g['state']=='running' for g in group),
            lateComplete=sum(g['state']=='complete' for g in late),
            searchAtLeast32=sum(g['search']['rounds']>=32 for g in group),
            actualPlacement=sum(g['truth']['actualPlacementPresent'] for g in group),
            retainedHistories=sum(g['audit']['histories'] for g in group),
            distinctEndpoints=sum(g['audit']['distinctEndpoints'] for g in group))
    checks['lateCompleteAtLeast12'] = counts['stream']['lateComplete'] >= 12
    checks['completeGainAtLeast12'] = counts['stream']['complete'] >= counts['cold']['complete']+12
    checks['atLeast32RoundsOn90PercentComplete'] = counts['stream']['searchAtLeast32'] >= .9*counts['stream']['complete']
    checks['actualPlacementNoRegression'] = counts['stream']['actualPlacement'] >= counts['cold']['actualPlacement']
    return dict(counts=counts, checks=checks, diagnosticGate=all(checks.values()), playingGames=0,
        strengthQualified=False, interpretation='Authentic transcript, uniform hidden-action prior and analytic finite-horizon rollout; not a learned or calibrated opponent policy. Per-query equal marginal budgets; streaming has charged earlier maintenance work.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes'];save(out/'inputs-before.json',pins)
            os.sched_setaffinity(0,{plan['cpus'][0]})
            save(out/'runtime.json',dict(cpus=plan['cpus'],workers=plan['workers'],load=os.getloadavg(),gpu=False,
                python=sys.version,host=os.uname().nodename,startedAt=datetime.now(timezone.utc).isoformat()))
            save(out/'contracts.json',contracts(plan['contractSeed'],ROOT/plan['library']))
            (out/'streams').mkdir();ctx=multiprocessing.get_context('spawn');queue=ctx.Queue()
            for cpu in plan['cpus']:queue.put(cpu)
            rows=[]
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=ctx,initializer=initialize,initargs=(queue,)) as pool:
                for future in as_completed([pool.submit(run_stream,j) for j in plan['jobs']]):
                    rows.append(future.result());tmp=out/'progress.tmp'
                    tmp.write_text(json.dumps(dict(completed=len(rows),total=len(plan['jobs']))));tmp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id'])
            for row,job in zip(rows,plan['jobs']):
                assert row['id']==job['id'];game=read(ROOT/job['truth'])
                for query in row['queries']:
                    folder=ROOT/job['output']/f"ply-{query['ply']:03d}"
                    for name in ('stream','cold'):
                        query['runs'][name]['truth']=truth_audit(read(folder/'query.json'),read(folder/(name+'-histories.json')),game)
                    save(folder/'truth-audit.json',{name:query['runs'][name]['truth'] for name in ('stream','cold')})
            save(out/'results.json',rows);save(out/'gate.json',summarize(rows))
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,provenancePassed=True,seconds=time.monotonic()-started,
                 finishedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()
