"""V2 preserves virtualenv interpreter identity; parallel fixed-work archival fitting under one source/compute owner."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware


def save(p,d):
    with p.open('x') as f:json.dump(d,f,indent=2,allow_nan=False);f.write('\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        python=ROOT/plan['python'];pins[str(python)]=sha(python)
        def verify():
            found={n:sha(ROOT/n) for n in pins};assert found==pins;return found
        save(out/'inputs-before.json',verify());save(out/'manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw=hardware(plan);save(out/'hardware.json',hw);lanes=hw['lanes'];assert len(lanes)>=1
        os.sched_setaffinity(0,{c for lane in lanes for c in lane});start=time.monotonic();failed=True
        def progress(stage):
            tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(status=stage)));tmp.replace(out/'progress.json')
        def run(command,folder,lane,timeout):
            folder.mkdir(exist_ok=False);began=time.monotonic();timedout=False
            full=['taskset','-c',','.join(map(str,lanes[lane])),str(python),'-B','-u',*command]
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(full,cwd=ROOT,stdout=stdout,stderr=stderr,pass_fds=(fd,),start_new_session=True,
                    env=dict(os.environ,PYTHONPATH=str(ROOT),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES=''))
                try:code=proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timedout=True;os.killpg(proc.pid,signal.SIGKILL);code=proc.wait()
                finally:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
            result=dict(command=full,cpus=lanes[lane],pid=proc.pid,returncode=code,timedOut=timedout,
                        seconds=time.monotonic()-began,ok=code==0 and not timedout)
            save(folder/'execution.json',result);return result
        try:
            progress('exporting-and-qualifying')
            from benchmarks.continuation_value.history_data import export,contracts
            from benchmarks.continuation_value.inventory import inventory
            from benchmarks.continuation_value.history_review import data_review,prediction_review
            inv=json.loads((ROOT/plan['inventory']).read_text());assert inventory()==inv
            save(out/'contracts.json',contracts())
            data=out/'data';data.mkdir();dataset=export(inv,data/'all.json')
            for split in ('train','validation','test'):save(data/f'{split}.json',[r for r in dataset['records'] if r['split']==split])
            save(out/'data-review.json',data_review(plan,out))
            freeze=subprocess.check_output([ROOT/'.tools/bin/uv','pip','freeze','--python',str(python)],text=True)
            assert freeze==(ROOT/plan['environmentFile']).read_text()
            save(out/'environment.json',dict(python=sys.version,interpreterSha256=sha(python),freeze=freeze))
            progress('training-six-models')
            specs=[(arm,seed) for arm in ('calibration','observation','history') for seed in plan['seeds']]
            # One long-lived worker per lane, never overlapping CPUs if memory
            # availability provides fewer than the requested six lanes.
            results=[]
            def lane_work(lane):
                local=[]
                for arm,seed in specs[lane::len(lanes)]:
                    target=out/f'{arm}-{seed}'
                    row=run(['benchmarks/continuation_value/history_fit.py','--plan',str(a.plan.resolve()),
                             '--arm',arm,'--seed',str(seed),'--output',str(target)],target,lane,1800)
                    local.append(row)
                    if not row['ok']:break
                return local
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                jobs=[pool.submit(lane_work,i) for i in range(len(lanes))]
                for future in as_completed(jobs):results.extend(future.result())
            save(out/'training-executions.json',results)
            assert len(results)==6 and all(r['ok'] for r in results)
            verify();progress('evaluating-once')
            r=run(['benchmarks/continuation_value/history_fit.py','--plan',str(a.plan.resolve()),
                   '--output',str(out),'--evaluate'],out/'evaluation-worker',0,600)
            assert r['ok'];save(out/'prediction-review.json',prediction_review(plan,out))
            failed=False
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)));raise
        finally:
            after={n:sha(ROOT/n) for n in pins};save(out/'inputs-after.json',after)
            unchanged=after==pins;failed|=not unchanged
            save(out/'terminal.json',dict(failed=failed,provenancePassed=unchanged,seconds=time.monotonic()-start,
                modelTrained=(out/'training-executions.json').exists(),strengthEvidence=False,defaultChanged=False))
            progress('failed' if failed else 'completed');assert unchanged


if __name__=='__main__':main()
