"""Paired consumed-development comparison: proposal versus opponent target.

All private exports seal before referee truth metrics. Both frozen model seeds
must pass; this study never trains, selects one seed, integrates or plays games.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import json,multiprocessing,os,platform,statistics,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.guidance_contracts import run,semantic
from benchmarks.history_particles.guidance_review import DirectScorer,audit
from benchmarks.history_particles.review import truth_audit,FowBoard,observation,fow_moves
from research.history_particles import Query
from research.history_particles_native import NativeHistorySampler
from research.history_expert_prior import ExpertPrior,ModeledHistorySampler

PRIORS=[];SCORERS=[]


def initialize(queue,models):
    import torch
    os.sched_setaffinity(0,{queue.get()});torch.set_num_threads(1);torch.set_num_interop_threads(1)
    global PRIORS,SCORERS
    PRIORS=[ExpertPrior(ROOT/p) for p in models]
    SCORERS=[DirectScorer(ROOT/p) for p in models]


def paired(job):
    folder=ROOT/job['folder'];folder.mkdir(exist_ok=False)
    data=read(ROOT/job['private']);end=job['ply']
    private=dict(side=data['side'],observations=data['observations'][:end+1],
        ownMoves={p:m for p,m in data['ownMoves'].items() if int(p)<=end},liveEndpoint=True)
    assert len(private['observations'])==end+1;save(folder/'query.json',private)
    rows={};exports={}
    for budget in ('fixed','wall'):
        order=job['order'] if budget=='fixed' else list(reversed(job['order']))
        for arm in order:
            index=None if arm=='baseline' else int(arm[-1])-1
            mode='prior' if arm.startswith('prior') else 'uniform'
            if index is not None:PRIORS[index].reset_cache()
            began=time.monotonic()
            if index is None:
                sampler=NativeHistorySampler(Query.from_private(private),job['particles'],job['seed'],library=ROOT/job['library'])
            else:
                sampler=ModeledHistorySampler(Query.from_private(private),job['particles'],job['seed'],library=ROOT/job['library'],
                    prior=PRIORS[index],target_mode=mode)
            slices=[]
            if budget=='fixed':
                step=sampler.advance(60.,max_work=job['fixedWork']);slices.append(step['elapsed'])
                if sampler.state=='running' and step['work']!=job['fixedWork']:raise TimeoutError('Fixed-work protective deadline')
            else:
                while sampler.state=='running':
                    left=job['seconds']-(time.monotonic()-began)
                    if left<=0:break
                    step=sampler.advance(min(left,job['sliceSeconds']));slices.append(step['elapsed'])
                    if sampler.state!='complete':assert not sampler.histories()
            elapsed=time.monotonic()-began;value=sampler.export();key=budget+'-'+arm
            save(folder/(key+'.json'),value);exports[key]=value
            if budget=='wall':
                assert elapsed<=job['seconds']+.5 and max(slices,default=0)<=job['sliceSeconds']+.5
                if sampler.state in ('complete','exhausted'):assert semantic(value)==semantic(exports['fixed-'+arm])
            # Audit time is outside the sampling budget and recorded separately.
            audit_start=time.monotonic();checked=audit(private,value,None if index is None else SCORERS[index],mode)
            rows[key]=dict(state=sampler.state,seconds=elapsed,auditSeconds=time.monotonic()-audit_start,
                completedPlies=sampler.depth,maxSliceSeconds=max(slices,default=0),transitions=sampler.transitions,
                guidance=value.get('expertGuidance'),**checked)
    result=dict(id=job['id'],case=job['case'],ply=end,cpu=sorted(os.sched_getaffinity(0)),runs=rows)
    save(folder/'summary.json',result);return result


def metrics(private,export,replay,full_private):
    import chess
    result=truth_audit(private,export,replay);end=len(private['observations'])-1
    board=FowBoard()
    for frame in replay['frames'][1:end+1]:board.push(chess.Move.from_uci(frame['move']))
    hidden=[i for i,c in enumerate(private['observations'][-1]) if c=='?']
    symbols='.pnbrqk';predictions=[defaultdict(float) for _ in range(64)]
    for row in export['histories']:
        b=FowBoard(row['fen'])
        for sq in hidden:
            piece=b.piece_at(sq);symbol=piece.symbol().lower() if piece else '.'
            predictions[sq][symbol]+=row['weight']
    total=[];occupied=[];empty=[]
    for sq in hidden:
        piece=board.piece_at(sq);actual=piece.symbol().lower() if piece else '.'
        probabilities=predictions[sq] if export['histories'] else {s:1/7 for s in symbols}
        assert abs(sum(probabilities.values())-1)<1e-9
        loss=sum((probabilities.get(s,0.)-float(s==actual))**2 for s in symbols)
        total.append(loss);(occupied if piece else empty).append(loss)
    support=0.
    if end+1<len(full_private['observations']):
        wanted=full_private['observations'][end+1];side=private['side']=='white'
        for row in export['histories']:
            b=FowBoard(row['fen']);legal=fow_moves(b)
            if b.turn==side:
                action=chess.Move.from_uci(full_private['ownMoves'][str(end+1)])
                legal=[action] if action in legal else []
            for move in legal:
                next_board=b.copy(stack=False);next_board.push(move)
                if observation(next_board,side)==wanted:
                    support+=row['weight'];break
    result.update(hiddenBrier=statistics.mean(total) if total else None,
        occupiedBrier=statistics.mean(occupied) if occupied else None,
        emptyBrier=statistics.mean(empty) if empty else None,
        nextObservationSupport=support,emptyOutputScoredUniform=not bool(export['histories']))
    return result


def summarize(rows,arms):
    aggregates={}
    for budget in ('fixed','wall'):
        for arm in arms:
            group=[r['runs'][budget+'-'+arm] for r in rows]
            aggregates[budget+'-'+arm]=dict(
                counts={s:sum(r['state']==s for r in group) for s in ('complete','exhausted','running')},
                meanSeconds=statistics.mean(r['seconds'] for r in group),
                actualEndpoints=sum(r['actualEndpointPresent'] for r in group),
                meanDistinctPaths=statistics.mean(r['distinctHistories'] for r in group),
                **{metric:statistics.mean(r[metric] for r in group if r[metric] is not None)
                   for metric in ('hiddenBrier','occupiedBrier','emptyBrier','nextObservationSupport')})
    baseline=aggregates['wall-baseline'];gates={}
    for arm in arms:
        if arm=='baseline':continue
        row=aggregates['wall-'+arm]
        gain=1-row['hiddenBrier']/baseline['hiddenBrier']
        checks=dict(completionNoRegression=row['counts']['complete']>=baseline['counts']['complete'],
            hiddenBrierGainAtLeast5Percent=gain>=.05,
            occupiedNoRegression=row['occupiedBrier']<=baseline['occupiedBrier'],
            emptyNoRegression=row['emptyBrier']<=baseline['emptyBrier'])
        gates[arm]=dict(passed=all(checks.values()),checks=checks,hiddenBrierRelativeGain=gain)
    return dict(aggregates=aggregates,arms=gates,
        proposalDevelopmentGate=all(gates['proposal'+str(i)]['passed'] for i in (1,2)),
        priorDevelopmentGate=all(gates['prior'+str(i)]['passed'] for i in (1,2)),
        strengthQualified=False,heldOutQualified=False,consumedDevelopment=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes'];save(out/'inputs-before.json',pins)
            import torch
            torch.set_num_threads(1);torch.set_num_interop_threads(1);os.sched_setaffinity(0,{plan['cpus'][0]})
            save(out/'runtime.json',dict(python=sys.version,platform=platform.platform(),torch=torch.__version__,
                cpus=plan['cpus'],workers=plan['workers'],gpu=False,load=os.getloadavg(),
                startedAt=datetime.now(timezone.utc).isoformat(),modelLoadOutsideQueryBudget=True,cacheColdEveryQuery=True))
            contracts=run(plan['contractSeed'],ROOT/plan['library'],[ROOT/p for p in plan['models']]);save(out/'contracts.json',contracts)
            (out/'paired').mkdir(exist_ok=False);rows=[]
            context=multiprocessing.get_context('spawn');queue=context.Queue()
            for cpu in plan['cpus']:queue.put(cpu)
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=context,initializer=initialize,initargs=(queue,plan['models'])) as pool:
                futures=[pool.submit(paired,j) for j in plan['jobs']]
                for f in as_completed(futures):
                    rows.append(f.result());temp=out/'progress.tmp';temp.write_text(json.dumps(dict(completed=len(rows),total=len(futures))))
                    temp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id']);byid={r['id']:r for r in rows}
            # No truth or next observations enter a live sampler. All actor
            # workers have exited before this descriptive post-seal analysis.
            for job in plan['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json')
                replay=read(ROOT/plan['truthReplays'][job['case']]);full_private=read(ROOT/job['private']);truth={}
                for budget in ('fixed','wall'):
                    for arm in plan['arms']:
                        key=budget+'-'+arm;truth[key]=metrics(private,read(folder/(key+'.json')),replay,full_private)
                        byid[job['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            save(out/'results.json',rows);save(out/'gate.json',summarize(rows,plan['arms']))
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                finishedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()
