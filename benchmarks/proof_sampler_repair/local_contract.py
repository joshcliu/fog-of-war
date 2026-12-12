"""Bounded local mathematical regression, separate from Sketch5 qualification."""
import argparse
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.proof_sampler_repair.source_contract import run,check


def child(path):
    plan=read(path);out=ROOT/plan['output'];out.mkdir()
    for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
    save(out/'protocol.json',plan);save(out/'host.json',dict(platform=platform.platform(),machine=platform.machine()))
    results={};builds={}
    for label,source in [('negative','proof_sampler'),('corrected','proof_sampler_repair')]:
        library=out/f'{label}.so';command=['c++','-std=c++17','-O3','-dynamiclib','-fPIC',str(ROOT/f'benchmarks/{source}/diagnostic.cpp'),'-o',str(library)]
        with (out/f'build-{label}.log').open('x') as log:subprocess.run(command,check=True,stdout=log,stderr=subprocess.STDOUT,timeout=90)
        builds[label]=dict(command=command,sha256=sha(library));save(out/f'build-{label}.json',builds[label])
        results[label]=run(plan,library,label)
        print(label,results[label],flush=True)
    save(out/'builds.json',builds)
    assert not results['negative']['passed'] and results['corrected']['passed']
    for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
    save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
    verified={label:check(read(out/f'source-contract-{label}.json'),plan) for label in results}
    assert verified==results
    save(out/'review.json',dict(passed=True,sourceAccounting=verified,sourcePins=len(plan['hashes']),playingStrength=False,
                               scope='Local two-source probability and deferred-deletion regression only; separate platform and seeds from Sketch5 qualification.'))


def main(path):
    plan=read(path);started=time.monotonic();out=ROOT/plan['output']
    with compute_slot(plan['id']):
        process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--plan',str(path),'--child'],cwd=ROOT,start_new_session=True,
                                 env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'})
        try:code=process.wait(timeout=plan['wallSeconds'])
        except subprocess.TimeoutExpired:
            for sig in (signal.SIGTERM,signal.SIGKILL):
                try:os.killpg(process.pid,sig)
                except ProcessLookupError:pass
                if sig==signal.SIGTERM:
                    try:process.wait(timeout=3)
                    except subprocess.TimeoutExpired:pass
            process.wait();code=124
        if out.is_dir():save(out/'watchdog.json',dict(seconds=time.monotonic()-started,limit=plan['wallSeconds'],exitCode=code))
        raise SystemExit(code)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--child',action='store_true');a=p.parse_args()
    child(a.plan.resolve()) if a.child else main(a.plan.resolve())
