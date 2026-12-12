"""One compute owner for the preregistered public policy cohort."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.public_policy.learning_data import ARMS,read,save,sha,export,contracts as data_contracts


def devices():
    p=subprocess.run(['nvidia-smi','--query-gpu=uuid,memory.total,memory.used,utilization.gpu',
                      '--format=csv,noheader,nounits'],capture_output=True,text=True)
    a=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],capture_output=True,text=True)
    found=[]
    if p.returncode==a.returncode==0:
        for line in p.stdout.splitlines():
            uuid,total,used,util=[x.strip() for x in line.split(',')]
            if float(total)>=32*1024 and float(used)<=512 and float(util)<=5 and uuid not in a.stdout:found.append(uuid)
    return dict(query=p.stdout,apps=a.stdout,errors=[p.stderr,a.stderr],available=found[:4])


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);args=ap.parse_args()
    plan=read(args.plan);assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes']);python=ROOT/plan['python']
        pins[str(python)]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());started=time.monotonic();failed=True;stop=threading.Event()
        hw=hardware(plan);gpu=devices();available=gpu['available'];assert available,'No idle GPU; no fits admitted'
        count=min(4,len(available),hw['workers'],max(0,(hw['memAvailableBytes']-32*1024**3)//(16*1024**3)))
        assert count>0;lanes=hw['lanes'][:count];uuids=available[:count]
        hw.update(lanes=lanes,workers=count,gpus=count,gpuSelection=gpu);save(out/'hardware.json',hw)
        os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        def progress(status):
            temp=out/'progress.tmp';temp.write_text(__import__('json').dumps(dict(status=status,seconds=time.monotonic()-started)))
            temp.replace(out/'progress.json')
        def run(command,folder,lane,uuid,timeout):
            folder.mkdir(exist_ok=False);begin=time.monotonic();reason=None;peak=0
            full=['taskset','-c',','.join(map(str,lanes[lane])),str(python),'-B','-u',*command]
            env=dict(os.environ,PYTHONPATH=str(ROOT),CUDA_VISIBLE_DEVICES=uuid or '',
                     OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUBLAS_WORKSPACE_CONFIG=':4096:8')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(full,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,pass_fds=(fd,),start_new_session=True)
                while proc.poll() is None:
                    try:peak=max(peak,int(Path(f'/proc/{proc.pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE'))
                    except FileNotFoundError:pass
                    if peak>16*1024**3:reason='worker RSS limit'
                    if time.monotonic()-begin>timeout:reason='worker elapsed limit'
                    if reason:os.killpg(proc.pid,signal.SIGKILL);break
                    time.sleep(.5)
                code=proc.wait()
            record=dict(ok=code==0 and reason is None,pid=proc.pid,command=full,cpus=lanes[lane],gpuUuid=uuid,
                        returncode=code,stopReason=reason,peakRssBytes=peak,seconds=time.monotonic()-begin)
            save(folder/'execution.json',record)
            if not record['ok']:stop.set()
            return record
        try:
            progress('qualifying-model-contracts')
            freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',str(python)],text=True)
            assert freeze==(ROOT/plan['environmentFile']).read_text()
            save(out/'environment.json',dict(python=sys.version,freeze=freeze,pythonSha256=sha(python)))
            save(out/'data-contracts.json',data_contracts())
            result=run(['benchmarks/public_policy/learning_contracts.py','--seed',str(plan['contractSeed']),
                        '--output',str(out/'model-contracts.json')],out/'contract-worker',0,uuids[0],300)
            assert result['ok'] and read(out/'model-contracts.json')['passed']
            data=out/'data';data.mkdir();save(out/'data-review.json',export(plan,data))
            progress('training-six-models');specs=[(arm,seed) for arm in ARMS for seed in plan['seeds']]
            def lane_work(lane):
                records=[]
                for arm,seed in specs[lane::count]:
                    if stop.is_set():break
                    target=out/f'{arm}-{seed}'
                    records.append(run(['benchmarks/public_policy/learning_fit.py','--plan',str(args.plan.resolve()),
                        '--arm',arm,'--seed',str(seed),'--device','cuda','--output',str(target)],target,lane,uuids[lane],1800))
                return records
            records=[]
            with ThreadPoolExecutor(max_workers=count) as pool:
                for future in as_completed([pool.submit(lane_work,i) for i in range(count)]):records.extend(future.result())
            save(out/'training-executions.json',records);assert len(records)==6 and all(r['ok'] for r in records)
            verify();progress('evaluating-locked-policies')
            result=run(['benchmarks/public_policy/learning_fit.py','--plan',str(args.plan.resolve()),
                        '--output',str(out),'--evaluate'],out/'evaluation-worker',0,None,1800)
            assert result['ok'];progress('independent-prediction-audit')
            result=run(['benchmarks/public_policy/learning_review.py','--plan',str(args.plan.resolve()),
                        '--output',str(out/'prediction-review.json'),'--replay-weights'],out/'review-worker',0,None,1800)
            assert result['ok'] and read(out/'prediction-review.json')['passed'];failed=False
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after)
            provenance=after==pins;failed|=not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=provenance,seconds=time.monotonic()-started,
                modelTrained=(out/'training-executions.json').exists(),strengthEvidence=False,defaultChanged=False))
            assert provenance


if __name__=='__main__':main()
