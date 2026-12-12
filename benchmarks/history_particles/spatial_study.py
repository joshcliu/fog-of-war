"""Registered teacher distillation, grouped validation and conditional sampler test."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import json,multiprocessing,os,platform,statistics,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.surrogate_data import select,collect,private_query
from benchmarks.history_particles.spatial_fit import fit,benchmark
from benchmarks.history_particles.spatial_contracts import run
from benchmarks.history_particles import spatial_compare


def progress(path,**value):
    # Immutable evidence uses save(); mutable progress explicitly uses replace.
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value));temp.replace(path)


def initialize(queue):
    import torch
    os.sched_setaffinity(0,{queue.get()});torch.set_num_threads(1);torch.set_num_interop_threads(1)


def cpu_pool(plan):
    ctx=multiprocessing.get_context('spawn');queue=ctx.Queue()
    for cpu in plan['cpus']:queue.put(cpu)
    return ProcessPoolExecutor(max_workers=plan['workers'],mp_context=ctx,initializer=initialize,initargs=(queue,))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes'];save(out/'inputs-before.json',plan['hashes'])
            import torch
            torch.set_num_threads(1);torch.set_num_interop_threads(1);os.sched_setaffinity(0,{plan['cpus'][0]})
            save(out/'runtime.json',dict(python=sys.version,torch=torch.__version__,platform=platform.platform(),load=os.getloadavg(),
                cpus=plan['cpus'],workers=plan['workers'],gpus=plan['gpus'],startedAt=datetime.now(timezone.utc).isoformat()))
            progress(out/'progress.json',stage='contracts');save(out/'contracts.json',run(plan['contractSeed'],ROOT/plan['library']))
            selection=select(ROOT,plan);save(out/'selection.json',selection)
            (out/'data').mkdir();jobs=[]
            for index,game in enumerate(selection['selected']):
                if game['split']=='inference':continue
                jobs.append(dict(root=str(ROOT),game=game,output=str((out/'data'/game['id']).relative_to(ROOT)),
                    seed=plan['dataSeed']+index,library=plan['library']))
            save(out/'collection-jobs.json',jobs);collection=[]
            with cpu_pool(plan) as pool:
                futures=[pool.submit(collect,j) for j in jobs]
                for future in as_completed(futures):
                    collection.append(future.result());progress(out/'progress.json',stage='collection',completed=len(collection),total=len(jobs))
            collection.sort(key=lambda c:c['game']['id']);save(out/'collection.json',collection)
            progress(out/'progress.json',stage='fit',completed=0,total=4);fit_jobs=[]
            for kind in ('additive','spatial'):
                for seed in plan['modelSeeds']:
                    index=len(fit_jobs)
                    fit_jobs.append(dict(root=str(ROOT),output=str((out/f'{kind}-{seed}').relative_to(ROOT)),
                        kind=kind,seed=seed,gpu=plan['gpus'][index],cpu=plan['fitCpus'][index],
                        epochs=plan['epochs'],collection=collection))
            save(out/'fit-jobs.json',fit_jobs);fitted=[]
            with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn')) as pool:
                futures=[pool.submit(fit,j) for j in fit_jobs]
                for future in as_completed(futures):
                    fitted.append(future.result());progress(out/'progress.json',stage='fit',completed=len(fitted),total=4)
            fitted.sort(key=lambda f:(f['kind'],f['seed']));save(out/'fits.json',fitted);checkpoints=[f['checkpoint'] for f in fitted]
            bench_jobs=[dict(root=str(ROOT),item=item,cpu=plan['cpus'][i%len(plan['cpus'])],checkpoints=checkpoints,library=plan['library'])
                for i,item in enumerate(collection) if item['game']['split']=='test'];benches=[]
            with cpu_pool(plan) as pool:
                futures=[pool.submit(benchmark,j) for j in bench_jobs]
                for future in as_completed(futures):
                    benches.append(future.result());progress(out/'progress.json',stage='cpu-benchmark',completed=len(benches),total=len(bench_jobs))
            save(out/'benchmarks.json',benches)
            speedups=[statistics.median(r['speedup'] for b in benches for r in b['results'] if r['model']==i) for i in range(4)]
            candidate_checks=[fitted[i+2]['predictionGate'] and speedups[i+2]>=4 and
                fitted[i+2]['test']['all']['mse']<=.9*fitted[i]['test']['all']['mse'] for i in range(2)]
            offline=all(candidate_checks)
            gate=dict(offlineGate=offline,spatialAdmission=candidate_checks,medianCpuSpeedups=speedups,modelPredictionGates=[f['predictionGate'] for f in fitted],
                samplerRun=False,playingGames=0,strengthQualified=False)
            save(out/'offline-gate.json',gate)
            if offline:
                jobs=[];arms=['baseline','exact','additive1','additive2','spatial1','spatial2']
                for game in selection['selected']:
                    if game['split']!='inference':continue
                    raw=read(ROOT/game['path'])
                    for side in (True,False):
                        for ply in (16,32,48):
                            index=len(jobs);identity=game['id']+('-white-' if side else '-black-')+str(ply)
                            jobs.append(dict(root=str(ROOT),game=game['id'],family=game['family'],path=game['path'],id=identity,ply=ply,
                                private=private_query(raw,side,ply),library=plan['library'],seed=plan['samplingSeed']+index,
                                order=arms[index%6:]+arms[:index%6],output=str((out/'sampling'/identity).relative_to(ROOT))))
                save(out/'sampling-jobs.json',jobs);(out/'sampling').mkdir();rows=[]
                ctx=multiprocessing.get_context('spawn');queue=ctx.Queue()
                for cpu in plan['cpus']:queue.put(cpu)
                with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=ctx,initializer=spatial_compare.initialize,
                    initargs=(queue,str(ROOT),checkpoints)) as pool:
                    futures=[pool.submit(spatial_compare.paired,j) for j in jobs]
                    for future in as_completed(futures):
                        rows.append(future.result());progress(out/'progress.json',stage='sampler',completed=len(rows),total=len(jobs))
                result=spatial_compare.finalize(ROOT,out,rows,jobs,plan['bootstrapSeed'])
                gate.update(samplerRun=True,samplingGate=result['samplingGate'])
            save(out/'gate.json',gate)
            after={p:sha(ROOT/p) for p in plan['hashes']};assert after==plan['hashes'];save(out/'inputs-after.json',after)
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,seconds=time.monotonic()-start,
                finishedAt=datetime.now(timezone.utc).isoformat()));progress(out/'progress.json',stage='complete')
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-start));raise


if __name__=='__main__':main()
