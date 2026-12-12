"""Matched fixed-budget order comparison; all six models seal before development."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.inventory_learning.spatial_data import read,save,sha
from benchmarks.inventory_learning.ordered_data import ARMS

def validate(plan):
    assert plan["arms"]==list(ARMS) and plan["fit"]["epochs"]%2==0
    assert len(plan["fit"]["seeds"])==2 and len(set(plan["fit"]["seeds"]))==2

def seal(plan):
    folder=ROOT/plan["output"];sealed={}
    for arm in ARMS:
        for seed in plan["fit"]["seeds"]:
            name=f"{arm}-{seed}";r=read(folder/name/"result.json")
            assert r["selected"]==r["epochs"][-1] and r["selected"]["epoch"]==plan["fit"]["epochs"]
            assert sha(ROOT/r["selected"]["checkpoint"])==r["selected"]["sha256"]
            assert r["developmentFilesOpened"]==0
            sealed[name]=r["selected"]
    save(folder/"sealed-models.json",sealed)
    return sealed
from benchmarks.inventory_learning.study import process_tree,devices


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and plan['scope']=='development-only-original-training-families'
    validate(plan)
    start=time.monotonic();failed=True;development=None;attempts=[];lock=threading.Lock()
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']}
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify())
        def progress(stage,row=None):
            with lock:
                if row is not None:attempts.append(row)
                temp=out/'progress.tmp'
                temp.write_text(json.dumps(dict(stage=stage,checkedAt=datetime.now(timezone.utc).isoformat(),
                    seconds=time.monotonic()-start,attempts=attempts)))
                temp.replace(out/'progress.json')
        hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        python=ROOT/plan['python']
        def run(command,folder,lane,timeout,uuid=None):
            folder.mkdir(exist_ok=False);begin=time.monotonic();peak=0;error=None
            cmd=['taskset','-c',','.join(map(str,lanes[lane])),str(python),'-B','-u',*map(str,command)]
            env=dict(os.environ,PYTHONPATH=str(ROOT),CUDA_VISIBLE_DEVICES=uuid or '',CUBLAS_WORKSPACE_CONFIG=':4096:8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                child=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,pass_fds=(fd,),start_new_session=True)
                try:
                    while child.poll() is None:
                        rss,_=process_tree(child.pid);peak=max(peak,rss)
                        if peak>plan['resources']['workerRssGiB']*1024**3:raise MemoryError('Worker RSS limit')
                        if time.monotonic()-begin>timeout:raise TimeoutError('Worker wall limit')
                        time.sleep(.25)
                except BaseException as exc:
                    error=repr(exc)
                    try:os.killpg(child.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                code=child.wait()
            record=dict(ok=code==0 and error is None,returncode=code,error=error,command=cmd,pid=child.pid,
                        cpus=lanes[lane],gpuUuid=uuid,peakRssBytes=peak,seconds=time.monotonic()-begin)
            save(folder/'execution.json',record);return record
        try:
            progress('qualifying-environment')
            expected=read(ROOT/plan['environmentReceipt'])
            freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',str(python)],text=True)
            assert freeze==expected['freeze'] and sha(python)==expected['pythonSha256']
            save(out/'environment.json',dict(python=sys.version,freeze=freeze,pythonSha256=sha(python)))
            r=run(['benchmarks/inventory_learning/ordered_device_contract.py','--plan',a.plan.resolve(),
                   '--output',out/'cpu-contract.json'],out/'cpu-contract-worker',0,600)
            progress('cpu-contract',r);assert r['ok'] and read(out/'cpu-contract.json')['passed']
            gpu=devices();available=gpu['available'][:min(4,len(lanes))]
            probes=[]
            for i,uuid in enumerate(available):
                record=run(['benchmarks/inventory_learning/ordered_device_contract.py','--plan',a.plan.resolve(),
                    '--gpu','--output',out/f'gpu-contract-{i}.json'],out/f'gpu-contract-worker-{i}',i,600,uuid)
                progress('gpu-contract',record);assert record['ok']
                checked=read(out/f'gpu-contract-{i}.json');assert checked['passed'] and checked['gpuProbe']['passed']
                probes.append(checked['gpuProbe'])
            # Select a backend before fitting from arithmetic-qualified fixture throughput only.
            # All arms use the same backend. CUDA needs a 20% projected batch-makespan benefit.
            import math
            number_fits=len(ARMS)*len(plan['fit']['seeds'])
            cpu_time=max(p['arms'][arm]['median']['cpu'] for p in probes for arm in ARMS) if probes else None
            gpu_time=max(p['arms'][arm]['median']['cuda'] for p in probes for arm in ARMS) if probes else None
            gpu_ok=bool(probes) and math.ceil(number_fits/len(available))*gpu_time<=.8*math.ceil(number_fits/len(lanes))*cpu_time
            selected=available if gpu_ok else [];device='cuda' if gpu_ok else 'cpu'
            fit_lanes=lanes[:len(selected)] if selected else lanes[:number_fits]
            save(out/'resource-allocation.json',dict(device=device,workers=len(fit_lanes),torchThreadsPerWorker=1,
                gpuQuery=gpu,selected=selected,reason='Qualified fixture projected makespan; 20% benefit required for GPU',
                maximumCpuBatchSeconds=cpu_time,maximumGpuBatchSeconds=gpu_time,lanes=lanes))
            index=read(ROOT/plan['dataIndex']);groups={s:{r['group'] for r in index['games'] if r['split']==s} for s in ('fit','development')}
            assert not groups['fit']&groups['development']
            assert all(r['originalSplit']=='train' for r in index['games'])
            jobs=[dict(arm=arm,seed=seed) for seed in plan['fit']['seeds'] for arm in ARMS]
            def fit(item,lane):
                arm,seed=item['arm'],item['seed']
                return dict(item,**run(['benchmarks/inventory_learning/ordered_fit.py','--plan',a.plan.resolve(),
                    '--arm',arm,'--seed',seed,'--device',device,'--output',out/f'{arm}-{seed}'],out/f'{arm}-{seed}',lane,plan['fit']['workerWallSeconds'],selected[lane] if selected else None))
            progress('training-six-models')
            records=schedule(jobs,fit_lanes,fit,lambda r:progress('training-six-models',r))
            assert len(records)==len(jobs) and all(r['ok'] for r in records),'Fit failure; development not evaluated'
            seal(plan);verify()
            evaluation_jobs=jobs
            def evaluate(item,lane):
                arm,seed=item['arm'],item['seed'];folder=out/f'evaluate-{arm}-{seed}'
                return dict(item,**run(['benchmarks/inventory_learning/ordered_evaluate.py','--plan',a.plan.resolve(),
                    '--arm',arm,'--seed',seed,'--output',folder],folder,lane,3600))
            progress('development-evaluation')
            records=schedule(evaluation_jobs,lanes,evaluate,lambda r:progress('development-evaluation',r))
            assert len(records)==len(evaluation_jobs) and all(r['ok'] for r in records)
            progress('independent-review')
            r=run(['benchmarks/inventory_learning/ordered_review.py','--plan',a.plan.resolve(),
                   '--output',out/'review'],out/'review',0,3600)
            progress('independent-review',r);assert r['ok']
            result=read(out/'review/result.json');assert result['integrityPassed']
            development=result['developmentGatePassed'];failed=False
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after)
            provenance=after==pins;failed|=not provenance
            save(out/'terminal.json',dict(failed=failed,provenancePassed=provenance,developmentGatePassed=development,
                seconds=time.monotonic()-start,developmentOnly=True,freshGeneralizationEvidence=False,
                strengthEvidence=False,automaticGames=False,defaultChanged=False))
            progress('failed' if failed else 'completed')
            assert provenance,'Pinned input changed'


if __name__=='__main__':main()
