"""Frozen-model, version-disjoint late-history qualification. No playing changes."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import json,multiprocessing,os,platform,random,statistics,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.guidance_study import initialize,paired,metrics,summarize
from benchmarks.history_particles.guidance_contracts import run


def qualify(rows,plan):
    development=summarize(rows,plan['arms']);groups=defaultdict(list)
    for row in rows:groups[row['family']].append(row)
    assert len(groups)==20 and all(len(v)==6 for v in groups.values())
    rng=random.Random(plan['bootstrapSeed']);families=sorted(groups)
    resamples=[[rng.randrange(20) for _ in range(20)] for _ in range(plan['bootstrapReplicates'])]
    gates={}
    for arm in plan['arms'][1:]:
        differences=[statistics.mean(r['runs']['wall-baseline']['hiddenBrier']-r['runs']['wall-'+arm]['hiddenBrier'] for r in groups[g]) for g in families]
        means=sorted(statistics.mean(differences[i] for i in sample) for sample in resamples)
        interval=[means[int(.025*len(means))],means[int(.975*len(means))]]
        latest=[r for r in rows if r['ply']==48]
        complete=sum(r['runs']['wall-'+arm]['state']=='complete' for r in latest)
        checks={**development['arms'][arm]['checks'],
                'pairedFamilyIntervalPositive':interval[0]>0,
                'atLeastHalfLateQueriesComplete':complete>=len(latest)/2}
        gates[arm]=dict(passed=all(checks.values()),checks=checks,
            hiddenBrierRelativeGain=development['arms'][arm]['hiddenBrierRelativeGain'],
            pairedFamilyBrierImprovement95=interval,lateComplete=complete,lateTotal=len(latest))
    return dict(aggregates=development['aggregates'],arms=gates,
        proposalHeldOutGate=all(gates['proposal'+str(i)]['passed'] for i in (1,2)),
        priorHeldOutGate=all(gates['prior'+str(i)]['passed'] for i in (1,2)),
        strengthQualified=False,playingGames=0,modelTraining=False,
        scope='20 whole version-disjoint families, both perspectives, plies16/32/48. Archive may be consumed by unrelated studies, but held out from frozen Current models and this history-guidance pipeline.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes'];save(out/'inputs-before.json',pins)
            selection=read(ROOT/plan['selection']);review=read(ROOT/plan['selectionReview'])
            assert review['passed'] and review['bothVersionsDisjoint'] and not review['outcomesUsed']
            selected={g['id']:g for g in selection['selected']};assert len(selected)==20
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
                futures={pool.submit(paired,j):j for j in plan['jobs']}
                for future in as_completed(futures):
                    row=future.result();job=futures[future];row['family']=job['family'];row['gameId']=job['gameId'];rows.append(row)
                    temp=out/'progress.tmp';temp.write_text(json.dumps(dict(completed=len(rows),total=len(futures))))
                    temp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id']);byid={r['id']:r for r in rows}
            for job in plan['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json')
                replay=read(ROOT/plan['truthReplays'][job['case']]);full_private=read(ROOT/job['private']);truth={}
                for budget in ('fixed','wall'):
                    for arm in plan['arms']:
                        key=budget+'-'+arm;truth[key]=metrics(private,read(folder/(key+'.json')),replay,full_private)
                        byid[job['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            save(out/'results.json',rows);save(out/'gate.json',qualify(rows,plan))
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                finishedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()
