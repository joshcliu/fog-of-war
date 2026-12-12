"""One owner for sealed private-belief representation fits and CPU evaluation."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.belief_value.data import read,save,sha


def devices():
    query=subprocess.run(['nvidia-smi','--query-gpu=uuid,memory.total,memory.used,utilization.gpu',
                          '--format=csv,noheader,nounits'],capture_output=True,text=True)
    apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],
                        capture_output=True,text=True)
    available=[]
    if query.returncode==apps.returncode==0:
        for line in query.stdout.splitlines():
            uuid,total,used,util=[s.strip() for s in line.split(',')]
            if float(total)>=32*1024 and float(used)<=512 and float(util)<=5 and uuid not in apps.stdout:
                available.append(uuid)
    return dict(query=query.stdout,queryError=query.stderr,apps=apps.stdout,appsError=apps.stderr,
                available=available[:2])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        inventory=read(ROOT/plan['inventory']);pins.update(inventory['files'])
        python=ROOT/plan['python'];pins[str(python)]=sha(python)
        def verify():
            found={n:sha(ROOT/n) for n in pins};assert found==pins;return found
        save(out/'inputs-before.json',verify());save(out/'manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw=hardware(plan);gpu=devices();uuids=gpu['available']
        # The reused placement helper admits 12GiB game workers. Model workers
        # have a 24GiB RSS budget, so apply their own memory admission as well.
        memory_lanes=max(0,(hw['memAvailableBytes']-32*1024**3)//
                         (plan['resources']['workerRssGiB']*1024**3))
        assert memory_lanes>0,'Insufficient available memory for one model worker'
        lanes=hw['lanes'][:min(len(uuids) or 2,memory_lanes)]
        uuids=uuids[:len(lanes)]
        hw.update(lanes=lanes,workers=len(lanes),gpus=len(uuids),gpuSelection=gpu)
        save(out/'hardware.json',hw);os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        started=time.monotonic();failed=True;stop=threading.Event()
        def progress(stage):
            temp=out/'progress.tmp';temp.write_text(__import__('json').dumps(dict(status=stage,seconds=time.monotonic()-started)))
            temp.replace(out/'progress.json')
        def run(arguments,folder,lane,device,uuid,timeout):
            folder.mkdir(exist_ok=False);begin=time.monotonic();reason=None;peak=0
            command=['taskset','-c',','.join(map(str,lanes[lane])),str(python),'-B','-u',
                     'benchmarks/belief_value/fit_v2.py','--plan',str(a.plan.resolve()),*arguments]
            env=dict(os.environ,PYTHONPATH=str(ROOT),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
                MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=uuid or '',CUBLAS_WORKSPACE_CONFIG=':4096:8')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,
                                      start_new_session=True,pass_fds=(fd,))
                while proc.poll() is None:
                    try:
                        rss=int(Path(f'/proc/{proc.pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
                        peak=max(peak,rss)
                    except FileNotFoundError: pass
                    if peak>24*1024**3:reason='RSS budget'
                    if time.monotonic()-begin>timeout:reason='watchdog'
                    if reason:
                        os.killpg(proc.pid,signal.SIGKILL);break
                    time.sleep(.5)
                code=proc.wait()
            result=dict(ok=code==0 and reason is None,returncode=code,stopReason=reason,
                command=command,pid=proc.pid,cpus=lanes[lane],device=device,gpuUuid=uuid,
                peakRssBytes=peak,seconds=time.monotonic()-begin,loadAfter=os.getloadavg())
            save(folder/'execution.json',result)
            if not result['ok']:stop.set()
            return result
        try:
            progress('contracts-and-private-data')
            from benchmarks.belief_value.data import contracts as data_contracts,export
            from benchmarks.belief_value.model_v2 import contracts as model_contracts
            from benchmarks.belief_value.model_review import data_review,prediction_review
            import importlib.util
            process_spec=importlib.util.spec_from_file_location('_fogitos_model_process_tree_v2',
                ROOT/'scripts/learning/process_tree.py')
            process_module=importlib.util.module_from_spec(process_spec)
            process_spec.loader.exec_module(process_module)
            process_contracts=process_module.contracts
            save(out/'contracts.json',dict(processTree=process_contracts(),data=data_contracts(),
                model=model_contracts(plan['contractSeed'])))
            freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',str(python)],text=True)
            assert freeze==(ROOT/plan['environmentFile']).read_text()
            save(out/'environment.json',dict(python=sys.version,freeze=freeze,interpreterSha256=sha(python)))
            data=out/'data';data.mkdir();export(plan,data);save(out/'data-review.json',data_review(plan,out))
            progress('training-eight-models');specs=[(arm,seed) for arm in ('calibration','history','marginal','joint') for seed in plan['seeds']]
            def lane_work(lane):
                results=[];uuid=uuids[lane] if uuids else None;device='cuda' if uuid else 'cpu'
                for arm,seed in specs[lane::len(lanes)]:
                    if stop.is_set():break
                    target=out/f'{arm}-{seed}'
                    results.append(run(['--arm',arm,'--seed',str(seed),'--output',str(target),'--device',device],
                                       target,lane,device,uuid,1800))
                return results
            executions=[]
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                for future in as_completed([pool.submit(lane_work,i) for i in range(len(lanes))]):
                    executions.extend(future.result())
            save(out/'training-executions.json',executions)
            assert len(executions)==8 and all(r['ok'] for r in executions)
            verify();progress('evaluating-frozen-models')
            result=run(['--evaluate','--output',str(out)],out/'evaluation-worker',0,'cpu',None,1800)
            assert result['ok'];save(out/'prediction-review.json',prediction_review(plan,out));failed=False
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));raise
        finally:
            after={n:sha(ROOT/n) for n in pins};save(out/'inputs-after.json',after)
            unchanged=after==pins;failed|=not unchanged
            save(out/'terminal.json',dict(failed=failed,provenancePassed=unchanged,seconds=time.monotonic()-started,
                modelTrained=(out/'training-executions.json').exists(),strengthEvidence=False,defaultChanged=False))
            progress('failed' if failed else 'completed');assert unchanged


if __name__=='__main__':main()
