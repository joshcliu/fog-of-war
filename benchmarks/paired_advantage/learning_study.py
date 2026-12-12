"""Strict corpus audit under its producing interpreter; unchanged learning fits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.paired_advantage.audit import inventory,export,save
from benchmarks.action_value.audit_evidence import read,sha
from benchmarks.paired_advantage.partition import contracts
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.public_policy.learning_study import devices
import importlib.util
_spec=importlib.util.spec_from_file_location('_action_value_process_tree',ROOT/'scripts/learning/process_tree.py')
_processes=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_processes)
process_tree=_processes.process_tree

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);assert plan['status']=='registered';corpus_path=ROOT/plan['corpusPlan'];corpus=read(corpus_path)
    assert plan['learning']==corpus['learning'] and sha(corpus_path)==plan['corpusPlanSha256']
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']};python=ROOT/plan['python'];pins[str(python.resolve())]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());start=time.monotonic();failed=True;trained=False;admitted=False
        hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane});attempts=[]
        def progress(stage):
            tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(status=stage,attempts=attempts,
                checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)))
            tmp.replace(out/'progress.json')
        def run(command,folder,lane,timeout,uuid=None,interpreter=None):
            folder.mkdir(exist_ok=False);begin=time.monotonic();peak=0;error=None
            cmd=['taskset','-c',','.join(map(str,lanes[lane])),str(interpreter or python),'-B','-u',*map(str,command)]
            env=dict(os.environ,PYTHONPATH=str(ROOT),CUDA_VISIBLE_DEVICES=uuid or '',OMP_NUM_THREADS='1',
                OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUBLAS_WORKSPACE_CONFIG=':4096:8')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,pass_fds=(fd,),start_new_session=True)
                try:
                    while child.poll() is None:
                        rss,_=process_tree(child.pid);peak=max(peak,rss)
                        if peak>8*1024**3:raise MemoryError('Worker RSS exceeded 8 GiB')
                        if time.monotonic()-begin>timeout:raise TimeoutError('Worker elapsed limit')
                        time.sleep(.25)
                except BaseException as exc:
                    error=repr(exc)
                    # These workers do not create actors, but keep cleanup scoped
                    # to this worker's descendants if a dependency ever does.
                    _,owned=process_tree(child.pid);groups={child.pid}
                    for pid in owned:
                        try:groups.add(os.getpgid(pid))
                        except ProcessLookupError:pass
                    groups.discard(os.getpgrp())
                    for group in groups:
                        try:os.killpg(group,signal.SIGKILL)
                        except ProcessLookupError:pass
                code=child.wait()
            record=dict(ok=code==0 and error is None,returncode=code,error=error,command=cmd,pid=child.pid,
                cpus=lanes[lane],gpuUuid=uuid,peakProcessTreeRssBytes=peak,seconds=time.monotonic()-begin)
            save(folder/'execution.json',record);return record
        try:
            progress('qualifying-fitting-environment')
            freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',str(python)],text=True)
            expected=read(ROOT/plan['environmentReceipt'])
            assert freeze==expected['freeze'] and sha(python)==expected['pythonSha256']
            save(out/'environment.json',dict(python=sys.version,freeze=freeze,pythonSha256=sha(python)))
            r=run(['benchmarks/paired_advantage/learning_contracts.py','--output',out/'synthetic-contracts'],
                  out/'synthetic-contract-worker',0,600)
            assert r['ok'] and read(out/'synthetic-contracts/result.json')['passed']
            progress('auditing-completed-corpus');save(out/'inventory-review.json',inventory(corpus_path))
            audit_python=ROOT/corpus['python']
            save(out/'audit-environment.json',dict(python=str(audit_python),pythonSha256=sha(audit_python),
                version=subprocess.check_output([str(audit_python),'--version'],text=True).strip(),
                auditor='benchmarks/paired_advantage/audit_case.py',auditorSha256=sha(ROOT/'benchmarks/paired_advantage/audit_case.py'),
                producingInterpreter=True,strictFeatureEqualityUnchanged=True))
            save(out/'partition-contracts.json',contracts());review_folder=out/'parent-reviews';review_folder.mkdir()
            def audit_parent(spec,lane):
                i=spec['index'];r=run(['benchmarks/paired_advantage/audit_case.py','--plan',corpus_path,'--index',i,
                    '--output',review_folder/f'parent-{i:02d}.json'],out/f'audit-{i:02d}',lane,600,interpreter=audit_python)
                return dict(spec=spec,**r)
            def publish(r):attempts.append(r);progress('auditing-completed-corpus')
            records=schedule([dict(index=i) for i in range(len(corpus['cases']))],lanes,audit_parent,publish)
            assert len(records)==len(corpus['cases']) and all(r['ok'] for r in records),'Corpus audit failed; no fits'
            review=export(corpus,review_folder,out/'data');save(out/'data-review.json',review)
            admitted=review['trainingAdmitted']
            if admitted:
                gpu=devices();selected=gpu['available'][:min(2,len(lanes))]
                count=min(2,len(lanes)) if not selected else len(selected)
                allocation=dict(selection=gpu,selected=selected,workers=count,device='cuda' if selected else 'cpu',
                    cpuFallbackAllowed=True,unchangedTrainingSpecification=True)
                save(out/'fitting-resources.json',allocation)
                progress('training-four-models');jobs=[(arm,seed) for arm in ('absolute','paired') for seed in plan['learning']['seeds']]
                stop=threading.Event()
                def lane_work(lane):
                    records=[]
                    for arm,seed in jobs[lane::count]:
                        if stop.is_set():break
                        r=run(['benchmarks/paired_advantage/fit.py','--plan',a.plan.resolve(),'--arm',arm,'--seed',seed,
                            '--device',allocation['device'],'--output',out/f'{arm}-{seed}'],out/f'{arm}-{seed}',lane,1800,
                            selected[lane] if selected else None)
                        records.append(r)
                        if not r['ok']:stop.set()
                    return records
                with ThreadPoolExecutor(max_workers=count) as pool:
                    futures=[pool.submit(lane_work,i) for i in range(count)]
                    records=[r for f in futures for r in f.result()]
                save(out/'training-executions.json',records)
                assert len(records)==4 and all(r['ok'] for r in records),'Fit failed; no retries or test evaluation'
                trained=True;verify();progress('evaluating-validation-sealed-models')
                r=run(['benchmarks/paired_advantage/fit.py','--plan',a.plan.resolve(),'--output',out,'--evaluate'],out/'evaluation-worker',0,1800)
                assert r['ok'];progress('independent-prediction-review')
                r=run(['benchmarks/paired_advantage/learning_review.py','--plan',a.plan.resolve(),'--output',out/'prediction-review.json'],out/'review-worker',0,1800)
                assert r['ok'] and read(out/'prediction-review.json')['passed']
            failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after);provenance=after==pins;failed|=not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=provenance,trainingAdmitted=admitted,
                modelTrained=trained,seconds=time.monotonic()-start,strengthEvidence=False,defaultChanged=False,automaticGames=False))
            assert provenance

if __name__=='__main__':main()
