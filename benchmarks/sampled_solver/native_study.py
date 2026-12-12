"""Build, qualify and measure both native solvers under one compute owner."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.sampled_solver.study import hardware,save,sha
from benchmarks.sampled_solver.external_study import summarize


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=json.loads(a.plan.read_text());assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        python=(ROOT/plan['python']).resolve();compiler=Path(shutil.which(plan['compiler'])).resolve()
        pins=dict(plan['hashes']);pins[str(python)]=sha(python);pins[str(compiler)]=sha(compiler)
        def hashes():return {p:sha(ROOT/p) for p in pins}
        before=hashes();save(out/'inputs-before.json',before);assert before==pins
        save(out/'manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),compiler=str(compiler),python=str(python)))
        hw=hardware(len(plan['cases']),plan);save(out/'hardware.json',hw)
        os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        started=time.monotonic();failed=True;attempts=[];binaries={}
        def progress(status):
            tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(status=status,attempts=attempts)));tmp.replace(out/'progress.json')
        def child(label,cmd,lane,timeout,folder):
            cpus=hw['lanes'][lane];command=['taskset','-c',','.join(map(str,cpus)),*map(str,cmd)]
            at=time.monotonic();killed=False
            env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
                     UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
            load=os.getloadavg()
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,
                                      start_new_session=True,pass_fds=(fd,))
                try:code=proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    killed=True;os.killpg(proc.pid,signal.SIGKILL);code=proc.wait()
            save(folder/'execution.json',dict(label=label,command=command,pid=proc.pid,returncode=code,
                 timedOut=killed,seconds=time.monotonic()-at,lane=lane,cpus=cpus,loadBefore=load,loadAfter=os.getloadavg()))
            assert code==0 and not killed,label+' failed'
        def probe(label,binary,lane,index=None):
            folder=out/label;folder.mkdir(exist_ok=False)
            cmd=[python,'-B',ROOT/'benchmarks/sampled_solver/native_probe.py','--plan',a.plan.resolve(),
                 '--output',folder,'--binary',binary]
            cmd+=['--contracts'] if index is None else ['--index',str(index)]
            child(label,cmd,lane,plan['childSeconds'],folder)
            return json.loads((folder/'result.json').read_text())
        try:
            progress('building')
            version=subprocess.check_output([compiler,'--version'],text=True)
            save(out/'compiler.json',dict(path=str(compiler),sha256=sha(compiler),version=version))
            for kind,flags in plan['buildFlags'].items():
                folder=out/('build-'+kind);folder.mkdir(exist_ok=False)
                binary=folder/'solver'
                child('build-'+kind,[compiler,*flags,ROOT/'research/sampled_solver/native.cpp','-o',binary],0,plan['buildSeconds'],folder)
                binaries[str(binary)]=sha(binary)
            save(out/'binaries-before.json',binaries)
            progress('sanitized-contracts')
            checks=probe('contracts-sanitized',out/'build-sanitized/solver',0);assert checks['passed']
            progress('release-contracts')
            checks=probe('contracts-release',out/'build-release/solver',0);assert checks['passed']
            rows={};progress('comparisons')
            with ThreadPoolExecutor(max_workers=len(hw['lanes'])) as pool:
                tasks={pool.submit(probe,f'case-{i}',out/'build-release/solver',i,i):i for i in range(len(plan['cases']))}
                for future in as_completed(tasks):
                    index=tasks[future]
                    try:rows[index]=future.result();attempts.append(dict(index=index,ok=True))
                    except BaseException as exc:attempts.append(dict(index=index,ok=False,error=repr(exc)))
                    progress('comparisons')
            assert len(rows)==len(plan['cases']) and all(x['ok'] for x in attempts),'Incomplete study; preserve without retry'
            gate=summarize(rows,plan);gate['nativeSpeedupEstablished']=gate['usefulnessPassed']
            gate['scope']='Fixed-game native dense versus native sampled only; no online controller or chess strength'
            save(out/'gate.json',gate);failed=False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            after=hashes();save(out/'inputs-after.json',after)
            binary_after={p:sha(Path(p)) for p in binaries};save(out/'binaries-after.json',binary_after)
            provenance=after==pins and binary_after==binaries;failed=failed or not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=provenance,seconds=time.monotonic()-started,
                 completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))
            assert provenance,'Source/compiler/interpreter/binary mutation'


if __name__=='__main__':main()
