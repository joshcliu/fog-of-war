"""Native exact-history rules: semantic parity and equal-clock development cost."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import json
import multiprocessing
import os
from pathlib import Path
import platform
import subprocess
import statistics
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.native_contracts import run,semantic
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.study_v2 import initialize
from benchmarks.history_particles.review import audit,truth_audit
from research.history_particles import Query,HistorySampler
from research.history_particles_lookahead import LookaheadHistorySampler
from research.history_particles_native import NativeHistorySampler


def paired(job):
    folder=ROOT/job['folder'];folder.mkdir(exist_ok=False)
    data=read(ROOT/job['private']);end=job['ply']
    private=dict(side=data['side'],observations=data['observations'][:end+1],
        ownMoves={p:m for p,m in data['ownMoves'].items() if int(p)<=end},liveEndpoint=True)
    assert len(private['observations'])==end+1;save(folder/'query.json',private)
    rows={};exports={}
    for mode in ('fixed','wall'):
        order=job['order'] if mode=='fixed' else list(reversed(job['order']))
        for arm in order:
            began=time.monotonic();cls=LookaheadHistorySampler if arm=='lookahead' else HistorySampler
            sampler=(NativeHistorySampler(Query.from_private(private),job['particles'],job['seed'],library=ROOT/job['library'])
                     if arm=='native' else cls(Query.from_private(private),job['particles'],job['seed']))
            slices=[]
            if mode=='fixed':
                step=sampler.advance(60.,max_work=job['fixedWork']);slices.append(step['elapsed'])
                if sampler.state=='running' and step['work']!=job['fixedWork']:
                    raise TimeoutError('Fixed-work protective deadline')
            else:
                while sampler.state=='running':
                    left=job['seconds']-(time.monotonic()-began)
                    if left<=0:break
                    step=sampler.advance(min(left,job['sliceSeconds']));slices.append(step['elapsed'])
                    if sampler.state!='complete':assert not sampler.histories()
            elapsed=time.monotonic()-began;value=sampler.export();key=mode+'-'+arm
            save(folder/(key+'.json'),value);checked=audit(private,value);exports[key]=value
            if mode=='wall':
                assert elapsed<=job['seconds']+.5 and max(slices,default=0)<=job['sliceSeconds']+.5
                if sampler.state in ('complete','exhausted'):
                    assert semantic(value)==semantic(exports['fixed-'+arm])
            rows[key]=dict(state=sampler.state,completedPlies=sampler.depth,seconds=elapsed,
                maxSliceSeconds=max(slices,default=0),transitions=sampler.transitions,
                lookahead=value.get('lookahead'),**checked)
    assert semantic(exports['fixed-lookahead'])==semantic(exports['fixed-native']),job['id']
    result=dict(id=job['id'],case=job['case'],ply=end,cpu=sorted(os.sched_getaffinity(0)),runs=rows)
    save(folder/'summary.json',result);return result


def summarize(rows,contracts):
    counts={}
    for mode in ('fixed','wall'):
        counts[mode]={}
        for arm in ('baseline','lookahead','native'):
            group=[r['runs'][mode+'-'+arm] for r in rows]
            counts[mode][arm]={s:sum(r['state']==s for r in group) for s in ('complete','exhausted','running')}
    ratios=[r['runs']['fixed-lookahead']['seconds']/r['runs']['fixed-native']['seconds'] for r in rows]
    median=statistics.median(ratios)
    native=counts['wall']['native']['complete']
    python=counts['wall']['lookahead']['complete']
    baseline=counts['wall']['baseline']['complete']
    passed=contracts['passed'] and median>=2. and native>=python+4 and native>=baseline
    return dict(mechanicsPassed=contracts['passed'],counts=counts,medianFixedWorkSpeedup=median,
        extraCompleteVersusPython=native-python,noRegressionVersusBaseline=native>=baseline,
        componentGatePassed=passed,strengthQualified=False,trainedModel=False,cacheUsed=False,
        interpretation='Exact native acceleration; consumed development, not game strength')



def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes'];save(out/'inputs-before.json',pins)
            save(out/'runtime.json',dict(python=sys.version,platform=platform.platform(),cpus=plan['cpus'],
                workers=plan['workers'],gpu=False,load=os.getloadavg(),startedAt=datetime.now(timezone.utc).isoformat()))
            library=out/'history_rules.so'
            command=['g++','-std=c++17','-O3','-shared','-fPIC','benchmarks/history_particles/native_kernel_v2.cpp','-o',str(library)]
            compiled=subprocess.run(command,capture_output=True,text=True,timeout=120,check=True)
            save(out/'build.json',dict(command=command,compiler=subprocess.check_output(['g++','--version'],text=True),
                stdout=compiled.stdout,stderr=compiled.stderr,librarySha256=sha(library)))
            contracts=run(plan['contractSeed'],library);save(out/'contracts.json',contracts)
            (out/'paired').mkdir(exist_ok=False);rows=[]
            context=multiprocessing.get_context('spawn');queue=context.Queue()
            for cpu in plan['cpus']:queue.put(cpu)
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=context,initializer=initialize,initargs=(queue,)) as pool:
                futures=[pool.submit(paired,j) for j in plan['jobs']]
                for f in as_completed(futures):
                    rows.append(f.result());temp=out/'progress.tmp';temp.write_text(json.dumps(dict(completed=len(rows),total=len(futures))))
                    temp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id']);byid={r['id']:r for r in rows}
            for j in plan['jobs']:
                folder=ROOT/j['folder'];private=read(folder/'query.json');replay=read(ROOT/plan['truthReplays'][j['case']]);truth={}
                for mode in ('fixed','wall'):
                    for arm in ('baseline','lookahead','native'):
                        key=mode+'-'+arm;truth[key]=truth_audit(private,read(folder/(key+'.json')),replay)
                        byid[j['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            gate=summarize(rows,contracts);save(out/'results.json',rows);save(out/'gate.json',gate)
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                finishedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()
