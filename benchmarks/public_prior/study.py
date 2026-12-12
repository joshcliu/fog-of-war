"""One source/compute owner for native qualification and eight private probes."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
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
from benchmarks.public_prior import build
from scripts.learning.process_tree import process_tree


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);args=ap.parse_args()
    plan=read(args.plan);assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        payload=ROOT/plan['payload'];manifest=read(payload/'package-manifest.json')
        for name,spec in manifest['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        for kind in ('python','learningPython'):
            path=ROOT/plan[kind];pins[str(path.resolve())]=sha(path)
        def verify():
            actual={name:sha(ROOT/name) for name in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());hw=hardware(plan);save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        began=time.monotonic();attempts=[];guard=threading.Lock();failed=True;stop=threading.Event()
        def progress(status):
            temp=out/'progress.tmp';temp.write_text(json.dumps(dict(status=status,attempts=attempts,seconds=time.monotonic()-began)))
            temp.replace(out/'progress.json')
        def run(label,command,lane=0,timeout=600):
            folder=out/label;folder.mkdir(exist_ok=False);start=time.monotonic();peak=0;reason=None
            full=['taskset','-c',','.join(map(str,lanes[lane])),*map(str,command)]
            env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONPATH=str(ROOT),
                PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(full,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,pass_fds=(fd,),start_new_session=True)
                while proc.poll() is None:
                    rss,_=process_tree(proc.pid);peak=max(peak,rss)
                    if peak>plan['resources']['workerRssGiB']*1024**3:reason='RSS limit'
                    if time.monotonic()-start>timeout:reason='elapsed limit'
                    if reason:
                        _,owned=process_tree(proc.pid);groups={os.getpgid(p) for p in owned if Path(f'/proc/{p}').exists()}
                        for g in groups:
                            if g!=os.getpgrp():
                                try:os.killpg(g,signal.SIGKILL)
                                except ProcessLookupError:pass
                        break
                    time.sleep(.25)
                code=proc.wait()
            row=dict(label=label,command=full,pid=proc.pid,cpus=lanes[lane],returncode=code,reason=reason,
                seconds=time.monotonic()-start,peakRssBytes=peak,ok=code==0 and reason is None)
            save(folder/'execution.json',row)
            with guard:attempts.append(row);progress(label)
            if not row['ok']:stop.set()
            assert row['ok'],label+' failed'
            return read(folder/'result.json') if (folder/'result.json').exists() else row
        python=ROOT/plan['python'];build_root=ROOT/plan['build'];built={}
        try:
            progress('building')
            built.update(build.prepare(plan))
            for arm in ('parent','candidate'):
                folder=build_root/arm
                run('build-'+arm,['env','CARGO_BUILD_JOBS=4','CARGO_TARGET_DIR='+str(folder/'cargo-target'),
                    'CARGO_HOME='+str(ROOT/plan['rustBase']/'cargo'),
                    'RUSTUP_HOME='+str(ROOT/plan['rustBase']/'rustup'),
                    'PATH='+str(ROOT/plan['rustBase']/'cargo/bin')+os.pathsep+os.environ['PATH'],
                    python.parent/'maturin','build','--release','--locked','--offline',
                    '--manifest-path',folder/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',folder/'wheels'])
                build.unpack(folder)
                built.update({str(p.relative_to(ROOT)):sha(p) for p in (folder/'native').rglob('*') if p.is_file()})
            save(out/'build-manifest.json',dict(hashes=built,protocolSha256=sha(args.plan)))
            def probe(label,arm,stage,mode='off',index=None,lane=0):
                command=[python,'-B','-u',ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                    python,'-B','-u',ROOT/'benchmarks/public_prior/probe.py','--plan',args.plan.resolve(),
                    '--arm',arm,'--stage',stage,'--mode',mode,'--output',out/label]
                if index is not None:command+=['--index',index]
                return run(label,command,lane,600)
            fingerprints=[probe('fingerprint-'+arm,arm,'fingerprint') for arm in ('frozen','parent','candidate')]
            assert fingerprints[0]==fingerprints[1]==fingerprints[2],'Frozen/parent/candidate off parity'
            contracts=probe('contracts','candidate','contracts');assert contracts['passed']
            run('conversion',[ROOT/plan['learningPython'],'-B',ROOT/'benchmarks/public_prior/export.py',
                              '--plan',args.plan.resolve()])
            assert read(out/'conversion.json')['passed']
            admission=out/'startup-slots';admission.mkdir()
            for i in range(2):(admission/str(i)).touch(exist_ok=False)
            results=[]
            def lane_work(lane):
                rows=[]
                for i in range(lane,len(plan['cases']),len(lanes)):
                    if stop.is_set():break
                    result={}
                    for name,arm,mode in [('parent','parent','off'),('off','candidate','off'),
                                           ('uniform','candidate','uniform'),('learned','candidate','learned')]:
                        result[name]=probe(f'case-{i}-{name}',arm,'private',mode,i,lane)
                    assert len({r['available'] for r in result.values()})==1,'Inconsistent reconstruction availability'
                    available=result['parent']['available']
                    if available:assert result['parent']['fixed']==result['off']['fixed'],'Private off parity'
                    rows.append(dict(index=i,available=available,
                        proposalCalls={k:v.get('proposalCalls',0) for k,v in result.items()},
                        changed=available and result['uniform']['fixed']!=result['learned']['fixed']))
                return rows
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                for future in as_completed([pool.submit(lane_work,i) for i in range(len(lanes))]):results+=future.result()
            assert len(results)==len(plan['cases'])
            available=sum(r['available'] for r in results);changed=sum(r['changed'] for r in results)
            active=sum(r['proposalCalls'].get('learned',0)>0 for r in results)
            passed=available>=6 and changed>=1 and active>=4
            save(out/'gate.json',dict(completed=True,passed=passed,mechanicsPassed=True,availableCases=available,
                changedCases=changed,activeCases=active,cases=sorted(results,key=lambda r:r['index']),
                strengthEvidence=False,automaticGames=False,defaultChanged=False))
            failed=False
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)));raise
        finally:
            after={name:sha(ROOT/name) for name in pins};save(out/'inputs-after.json',after)
            build_after={name:sha(ROOT/name) for name in built};save(out/'build-after.json',build_after)
            clean=after==pins and build_after==built;failed|=not clean
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(completed=not failed,provenancePassed=clean,
                seconds=time.monotonic()-began,strengthEvidence=False,defaultChanged=False))
            assert clean


if __name__=='__main__':main()
