"""Controlled CPU-lane calibration, followed by a gated tree-reuse diagnostic.

The parent owns compute_slot for the complete batch. No arbitrary parallel jobs
are enabled. Existing sequential experiments must finish before this is run.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import itertools
import json
import math
import os
from pathlib import Path
import random
import signal
import statistics
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from compute_slot import compute_slot
from calibrate_parallel import sha, quantile, fixture, decide
from referee import Bot
from run_depth_eval import audit_pair, audit_depth, verify_files

LANES = [[126,127,254,255],[124,125,252,253],[122,123,250,251],[120,121,248,249]]
LINUX = ROOT / 'results/sketch5-2026-10-25'
OUT = ROOT / 'results/sketch5-parallel-2026-10-25'
PLAN = ROOT / 'benchmarks/plans/sketch5-parallel-2026-10-25.json'


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, indent=2) + '\n'); temp.replace(path)


def hardware_gate():
    if os.uname().nodename != 'sketch5.csail.mit.edu':
        raise RuntimeError('Server-only study')
    available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                         if line.startswith('MemAvailable:'))) * 1024
    if available < 32 * 1024**3:
        raise RuntimeError('Less than32GiB available; preserve attempt and review shared load')
    for lane in LANES:
        for a,b in zip(lane[:2], lane[2:]):
            siblings = Path(f'/sys/devices/system/cpu/cpu{a}/topology/thread_siblings_list').read_text().strip()
            if siblings != f'{a},{b}':
                raise RuntimeError('Unexpected CPU topology: ' + siblings)
    nodes={p.name for lane in LANES for cpu in lane
           for p in Path(f'/sys/devices/system/cpu/cpu{cpu}').glob('node[0-9]*')}
    if len(nodes)!=1:raise RuntimeError('CPU lanes do not share one NUMA node')
    if len(set(itertools.chain.from_iterable(LANES))) != 16:
        raise RuntimeError('Overlapping CPU lanes')
    return {'memAvailableBytes': available, 'loadAverage': os.getloadavg(), 'lanes': LANES,'numaNodes':sorted(nodes)}


def pin(lane, command):
    return ['taskset', '-c', ','.join(map(str, LANES[lane])), *map(str, command)]


def process_tree(pid):
    """Inspect only descendants of the owned worker, including separate sessions."""
    seen = set(); todo = [pid]; total = 0
    while todo:
        child = todo.pop()
        if child in seen: continue
        seen.add(child)
        try:
            total += int(Path(f'/proc/{child}/statm').read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE')
            todo.extend(map(int, Path(f'/proc/{child}/task/{child}/children').read_text().split()))
        except (FileNotFoundError, ProcessLookupError):
            pass
    return total, seen


def run_logged(command, directory, lane, *, timeout=3600, input_text=None, slot_fd=None):
    directory.mkdir(parents=True, exist_ok=False)
    save(directory/'command.json', {'command':list(map(str,command)), 'cpuLane':LANES[lane]})
    input_path = directory/'input.txt'
    input_path.write_text(input_text or '')
    start = time.monotonic(); peak = 0
    with input_path.open() as source, (directory/'stdout.txt').open('w') as out, (directory/'stderr.txt').open('w') as err:
        child = subprocess.Popen(pin(lane,command),cwd=ROOT,stdin=source,stdout=out,stderr=err,
                                 start_new_session=True,pass_fds=(() if slot_fd is None else (slot_fd,)))
        try:
            while child.poll() is None:
                rss,_ = process_tree(child.pid);peak = max(peak,rss)
                if time.monotonic()-start > timeout:
                    raise TimeoutError('Worker exceeded registered wall-clock limit')
                time.sleep(.5)
        except BaseException as error:
            # Referee bots start their own sessions, so killing only the referee
            # process group would leave their search engines consuming compute.
            _,owned = process_tree(child.pid);groups={child.pid}
            for pid in owned:
                try: groups.add(os.getpgid(pid))
                except ProcessLookupError: pass
            groups.discard(os.getpgrp())
            for sig in (signal.SIGTERM,signal.SIGKILL):
                for group in groups:
                    try: os.killpg(group,sig)
                    except ProcessLookupError: pass
                if sig==signal.SIGTERM:
                    try: child.wait(timeout=5)
                    except subprocess.TimeoutExpired: pass
            child.wait()
            save(directory/'execution.json',{'error':repr(error),'returncode':child.returncode,
                 'elapsedSeconds':time.monotonic()-start,'peakProcessTreeRssBytes':peak})
            raise
    result = {'returncode':child.returncode,'elapsedSeconds':time.monotonic()-start,'peakProcessTreeRssBytes':peak}
    save(directory/'execution.json',result)
    return result


def condition(spec, workers):
    prepared = []
    try:
        for lane in range(4):
            dest=OUT/'micro'/spec['id']/str(workers)/str(lane);dest.mkdir(parents=True,exist_ok=False)
            side,views,legal=fixture(spec['fixture'])
            root=LINUX/('incumbent' if spec['config']=='incumbent-depth1' else 'candidate')
            extra=[] if spec['config']=='incumbent-depth1' else ['--eval-depth-policy','clock']
            metrics=dest/'metrics.jsonl'
            cmd=[root/'reference/assets/obscuro','--mode','research','--seconds','1','--worlds','256',
                 '--capacity','1000000','--retained-worlds','4096','--seed',str(spec['seed']+lane),'--metrics',metrics,*extra]
            bot=Bot(pin(lane,cmd),side,180,2)
            prepared.append((bot,metrics,legal))
            for ply,view in enumerate(views): bot.observe(view,ply)
        start=time.monotonic();rows=[]
        for offset in range(0,4,workers):
            wave=prepared[offset:offset+workers]
            if workers==1: rows.append(decide(wave[0]))
            else:
                barrier=threading.Barrier(len(wave))
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    jobs=[pool.submit(decide,item,barrier) for item in wave]
                    rows.extend(f.result() for f in jobs)
        return {'rows':rows,'elapsed':time.monotonic()-start}
    finally:
        for bot,_,_ in prepared: bot.close()


def micro_report(blocks):
    gm=lambda xs: math.exp(statistics.mean(math.log(x) for x in xs))
    result={}
    for workers in (2,4):
        errors=[];groups={};cluster=[];speedups=[];latencies={1:[],workers:[]}
        for block in blocks:
            block_ratios=[]
            for lane in range(4):
                a,b=block['conditions']['1']['rows'][lane],block['conditions'][str(workers)]['rows'][lane]
                for count,row in ((1,a),(workers,b)):
                    if row.get('failure') or row.get('metrics',{}).get('fallback'):
                        errors.append({'block':block['id'],'lane':lane,'workers':count,'record':row})
                    else: latencies[count].append(row['latency'])
                for key in ('expansions','iterations'):
                    x,y=a.get('metrics',{}).get(key,0),b.get('metrics',{}).get(key,0)
                    if x<=0 or y<=0:
                        errors.append({'block':block['id'],'lane':lane,'metric':key});continue
                    ratio=y/x
                    groups.setdefault(f"{block['config']}/lane{lane}/{key}",[]).append(ratio)
                    if key=='expansions':block_ratios.append(ratio)
            if len(block_ratios)==4:cluster.append(gm(block_ratios))
            speedups.append(block['conditions']['1']['elapsed']/block['conditions'][str(workers)]['elapsed'])
        means={k:gm(v) for k,v in groups.items()}
        rng=random.Random(7980)
        boot=[gm(rng.choices(cluster,k=len(cluster))) for _ in range(10000)] if cluster else []
        interval=[quantile(boot,.025),quantile(boot,.975)] if boot else None
        latency_ratio=quantile(latencies[workers],.95)/quantile(latencies[1],.95) if all(latencies.values()) else None
        speedup=statistics.median(speedups) if speedups else None
        passed=(len(blocks)==24 and len(means)==16 and len(cluster)==24 and not errors
                and all(.9<=v<=1.1 for v in means.values()) and .9<=interval[0] and interval[1]<=1.1
                and latency_ratio<=1.1 and speedup >= {2:1.6,4:2.8}[workers])
        result[str(workers)]={'passed':bool(passed),'groupRatios':means,'expansionRatio':gm(cluster) if cluster else None,
            'clusterBootstrap95':interval,'p95LatencyRatio':latency_ratio,'medianDecisionThroughputSpeedup':speedup,'errors':errors}
    return result


def full_games(workers,slot_fd):
    base=json.loads((LINUX/'locked-plan.json').read_text())['stages'][1]['jobs'][0]['args']
    reports=[];start=time.monotonic()
    jobs=[(seed,color,lane) for color in ('white','black') for lane,seed in enumerate(range(49101,49105))]
    for start_index in range(0,len(jobs),workers):
        hardware_gate()
        def play(job):
            seed,color,lane=job;folder=OUT/'games'/str(workers)/f'{seed}-{color}'
            args=list(base);args[args.index('--seed')+1]=str(seed);args[args.index('--colors')+1]=color
            run=run_logged([sys.executable,'-u',ROOT/'benchmarks/reference_match.py',*args,'--output',folder/'game'],folder,lane,slot_fd=slot_fd)
            report=audit_pair(folder/'game',2,1);report.update(audit_depth(folder/'game'));report.update(run)
            save(folder/'audit.json',report)
            return report
        with ThreadPoolExecutor(max_workers=workers) as pool:
            reports.extend(pool.map(play,jobs[start_index:start_index+workers]))
        if any(r['candidateForfeits'] or r['opponentForfeits'] or r['clockAnomalies'] or r['returncode'] for r in reports):
            raise RuntimeError('Full-game calibration failed; attempts retained')
    return {'passed':len(reports)==8,'games':8,'wallSeconds':time.monotonic()-start,'reports':reports}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--then-tree-study',action='store_true')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=False)
    progress={'status':'waiting for compute slot','host':os.uname().nodename,'pid':os.getpid(),
              'startedAt':datetime.now(timezone.utc).isoformat(),'planSha256':sha(PLAN)}
    save(OUT/'progress.json',progress)
    try:
        with compute_slot('Sketch5 controlled parallel calibration and gated tree diagnostic') as slot_fd:
            hardware=hardware_gate();save(OUT/'hardware.json',hardware)
            original=json.loads((LINUX/'locked-plan.json').read_text());verify_files(original)
            hashes={str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),PLAN,
                ROOT/'benchmarks/sketch5_tree_reuse.py',ROOT/'benchmarks/tree_reuse_probe.cpp',
                ROOT/'benchmarks/plans/sketch5-tree-reuse-2026-10-25.json',
                ROOT/'benchmarks/calibrate_parallel.py',ROOT/'benchmarks/compute_slot.py',
                ROOT/'tests/test_sketch5_parallel.py',ROOT/'scripts/remote_worker.py']}
            save(OUT/'provenance.json',{'files':hashes,'baselinePlanSha256':sha(LINUX/'locked-plan.json')})
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_sketch5_parallel.py','-v'],cwd=ROOT,check=True,pass_fds=(slot_fd,))
            if args.then_tree_study:
                from sketch5_tree_reuse import preflight
                preflight(OUT/'preflight',slot_fd)
            blocks=[];orders=list(itertools.permutations((1,2,4)))
            for repeat in range(6):
                for config in ('incumbent-depth1','candidate-clock-depth'):
                    for view in ('white','black'):
                        spec={'id':f'{repeat}-{config}-{view}','config':config,'fixture':view,'seed':49001+4*len(blocks)}
                        hardware_gate();conditions={}
                        for workers in orders[repeat]:conditions[str(workers)]=condition(spec,workers)
                        blocks.append(dict(spec,conditions=conditions))
                        with (OUT/'blocks.jsonl').open('a') as handle:handle.write(json.dumps(blocks[-1])+'\n')
                        progress.update(status='microbenchmark',completedBlocks=len(blocks));save(OUT/'progress.json',progress)
                        print('Microbenchmark block',len(blocks),'/24',flush=True)
            result=micro_report(blocks);save(OUT/'micro-summary.json',result)
            eligible=[n for n in (2,4) if result[str(n)]['passed']]
            if not eligible:
                progress.update(status='complete; throughput gate failed; no parallel experiment launched')
            else:
                full={}
                for count in (2,1,4):
                    if count==1 or count in eligible:
                        progress.update(status=f'full-game validation: {count} workers');save(OUT/'progress.json',progress)
                        full[str(count)]=full_games(count,slot_fd);save(OUT/'full-game-summary.json',full)
                verify_files(original)
                if any(sha(ROOT/name)!=digest for name,digest in hashes.items()):raise RuntimeError('Study source changed')
                selected=max(eligible)
                save(OUT/'selection.json',{'workers':selected,'microGatePassed':True,'fullGameGatePassed':True,
                     'strengthEvidence':False,'sourceHashes':hashes})
                progress.update(status='parallel throughput validated',selectedWorkers=selected)
                if args.then_tree_study:
                    progress.update(status='running tree-reuse diagnostic',selectedWorkers=selected);save(OUT/'progress.json',progress)
                    from sketch5_tree_reuse import run_study
                    run_study(selected,slot_fd)
                    progress.update(status='complete; parallel tree-reuse diagnostic finished')
    except BaseException as error:
        progress.update(status='stopped; review required',error=repr(error));raise
    finally:
        progress['checkedAt']=datetime.now(timezone.utc).isoformat();save(OUT/'progress.json',progress)


if __name__=='__main__':main()
