"""User-amended parallel continuation; immutable bots and exactly the unplayed seeds."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_issue_combination.remainder import read, digest, key, label, suffix, contracts
from benchmarks.sketch5_parallel import save


def allocate(topology, available_bytes, count, resource):
    """Two physical cores and their SMT siblings per game; no repeated CPUs."""
    nodes = {}
    seen = set()
    for cpu, info in sorted(topology.items(), key=lambda x: int(x[0])):
        siblings = tuple(info['siblings'])
        if siblings in seen: continue
        seen.add(siblings)
        assert len(siblings) == 2 and int(cpu) in siblings
        nodes.setdefault(info['node'], []).append(siblings)
    lanes = []
    for node, cores in sorted(nodes.items()):
        for i in range(0, len(cores)-1, 2):
            lanes.append(list(cores[i]+cores[i+1]))
    capacity = max(0, (available_bytes-resource['reserveGiB']*1024**3)//
                   (resource['rssGateGiB']*1024**3))
    n = min(count, resource.get('maximumWorkers', count), len(lanes), capacity)
    assert n > 0, 'Insufficient free memory for even one bounded game'
    lanes = lanes[:n]
    assert len(set(c for lane in lanes for c in lane)) == 4*n
    return lanes


def hardware(resource, count):
    assert os.uname().nodename == 'sketch5.csail.mit.edu'
    mem = int(next(s.split()[1] for s in Path('/proc/meminfo').read_text().splitlines()
                   if s.startswith('MemAvailable:')))*1024
    topology = {}
    for p in Path('/sys/devices/system/cpu').glob('cpu[0-9]*'):
        siblings = list(map(int, (p/'topology/thread_siblings_list').read_text().strip().split(',')))
        nodes = [x.name for x in p.glob('node[0-9]*')]; assert len(nodes) == 1
        topology[p.name[3:]] = dict(siblings=siblings, node=nodes[0])
    lanes = allocate(topology, mem, count, resource)
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), lanes=lanes,
        memAvailableBytes=mem, loadAverage=os.getloadavg(), topology=topology,
        cpuPressure=Path('/proc/pressure/cpu').read_text(),
        memoryPressure=Path('/proc/pressure/memory').read_text(),
        hostLoadIsAdmissionGate=False, gpus=0)


def schedule(specs, lanes, play, publish):
    """Bounded ownership: each spec starts at most once; failed workers are not retried."""
    pending = iter(specs); finished = []; failed = False
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        live = {}
        def start(lane):
            spec = next(pending, None)
            if spec is None: return
            live[pool.submit(play, spec, lane)] = (spec, lane)
        for lane in range(len(lanes)): start(lane)
        while live:
            done, _ = wait(live, return_when=FIRST_COMPLETED)
            ready = []
            for future in done:
                spec, lane = live.pop(future)
                try: row = future.result()
                except BaseException as e: row = dict(spec=spec, lane=lane, error=repr(e), ok=False)
                finished.append(row); failed |= not row['ok']; ready.append(lane)
                publish(row)
            if not failed:
                for lane in sorted(ready): start(lane)
    return finished


def scheduler_contracts():
    topology = {str(c):dict(siblings=[c%4,c%4+4],node='n') for c in range(8)}
    resource = dict(reserveGiB=16, rssGateGiB=6)
    assert allocate(topology, 28*1024**3, 8, resource) == [[0,4,1,5],[2,6,3,7]]
    assert len(allocate(topology, 22*1024**3, 8, resource)) == 1
    barrier = threading.Barrier(2); started=[]; lock=threading.Lock()
    def worker(spec, lane):
        with lock: started.append(spec)
        if spec < 2: barrier.wait(timeout=10)
        return dict(spec=spec, lane=lane, ok=True)
    rows=schedule(list(range(6)), [0,1], worker, lambda _:None)
    assert sorted(started)==list(range(6)) and len(rows)==6
    barrier=threading.Barrier(2);started=[]
    def failing(spec,lane):
        with lock: started.append(spec)
        barrier.wait(timeout=10)
        if spec==0: raise RuntimeError('intentional failure')
        time.sleep(.05)
        return dict(spec=spec,lane=lane,ok=True)
    rows=schedule(list(range(6)),[0,1],failing,lambda _:None)
    assert sorted(started)==[0,1] and sum(not r['ok'] for r in rows)==1
    return dict(passed=True, disjointLanes=True, actualConcurrency=2,
                noDuplicates=True, failureStopsNewAdmissions=True, noRetries=True,
                inheritedContracts=contracts())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and plan['userComputeAmendment']
    from benchmarks.compute_slot import compute_slot
    import benchmarks.sketch5_parallel as parallel
    from benchmarks.misty_issue_combination.closed_review import review
    from benchmarks.misty_issue_combination.cohort_selection import ARMS,select
    from benchmarks.misty_validation.contracts import summarize
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        original=read(ROOT/plan['originalPlan']);previous=ROOT/original['output']
        old=read(previous/'progress.json')
        state=read(ROOT/'results/remote-jobs'/original['id']/'state.json')
        remaining=suffix(original,old,state);assert remaining==plan['games']
        assert len(old['games'])==plan['inheritedGames']==38 and len(remaining)==34
        def verify():
            pins=dict(original['hashes'])
            groups=[read(ROOT/path)['hashes'] for path in original['artifactManifests']]
            groups.extend([read(previous/'frozen-manifest.json')['generatedHashes'],
                           plan['hashes'],plan['serverOnlyHashes']])
            for group in groups:
                for path,value in group.items():
                    assert path not in pins or pins[path]==value,path
                    pins[path]=value
            for path,want in pins.items(): assert digest(ROOT/path)==want,path
            return dict(checkedAt=datetime.now(timezone.utc).isoformat(),hashes=pins)
        save(out/'verified-inputs-before.json',verify())
        inherited=read(ROOT/plan['inheritedPreflight'])
        assert inherited['passed'] and inherited['inheritedGames']==38 and inherited['newGames']==0
        save(out/'scheduler-contracts.json',scheduler_contracts())
        hardware_info=hardware(plan['resources'],len(remaining));save(out/'hardware.json',hardware_info)
        lanes=hardware_info['lanes'];parallel.LANES=lanes
        # The old launcher has process affinity, not a cpuset. Expand only this
        # owned child and explicitly pin every match to a separate group.
        os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        python=Path(read(ROOT/original['manifest'])['python'])
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            def affinity(lane):
                folder=out/'affinity'/str(lane)
                r=parallel.run_logged([python,'-c',
                    'import os,json; print(json.dumps(sorted(os.sched_getaffinity(0))))'],
                    folder,lane,timeout=30,slot_fd=fd)
                assert r['returncode']==0 and read(folder/'stdout.txt')==sorted(lanes[lane])
            list(pool.map(affinity,range(len(lanes))))
        save(out/'preflight.json',dict(passed=True,lanes=lanes,workerCount=len(lanes),
            planSha256=digest(a.plan),unchangedBotArtifacts=True,sourceUploadedDuringRun=False))
        progress=dict(status='running parallel games',attempts=[],games=[],stages={},
            active=[],inheritedGames=38,partial=True,selected=None,defaultChanged=False,
            workerCount=len(lanes),resourceSegment='parallel amendment November 11')
        lock=threading.RLock();deadline=min(time.time()+plan['wallSeconds'],
            datetime.fromisoformat(plan['originalDeadlineUtc']).timestamp())
        assert deadline>time.time()+original['screen']['maxGameSeconds'], 'Insufficient original wall budget'
        def record():
            progress['checkedAt']=datetime.now(timezone.utc).isoformat();save(out/'progress.json',progress)
        def totals(games,attempts,from_old=False):
            result={}
            for arm in ARMS:
                subset=[g for g in games if g['arm']==arm]
                audits=[]
                for g in subset:
                    base=previous if from_old and key(g) in {key(x) for x in old['games']} else out
                    path=base/label(g)/'game/audit.json'
                    if path.exists():audits.append(read(path))
                expected=[('parent',s['seed'],s['color']) for s in (original['games'] if from_old else remaining) if s['arm']==arm]
                rows=summarize(subset,audits,[x for x in attempts if x['arm']==arm],expected)
                rows.pop('goalScoreReached')
                rows.update(candidateForfeits=sum(x['candidateForfeits'] for x in audits),
                    opponentForfeits=sum(x['opponentForfeits'] for x in audits))
                rows['screenPassed']=bool(rows['games']==rows['expectedGames']==24 and not rows['partial']
                    and rows['cleanAudits'] and rows['points']>=15 and not rows['candidateForfeits'] and not rows['opponentForfeits'])
                result[arm]=rows
            return result
        def update_scores():
            order={key(s):i for i,s in enumerate(remaining)}
            progress['games'].sort(key=lambda s:order[key(s)])
            progress['attempts'].sort(key=lambda s:order[key(s)])
            segment=totals(progress['games'],progress['attempts'])
            combined=totals(old['games']+progress['games'],old['attempts']+progress['attempts'],True)
            progress['stages']={'screen:'+k:v for k,v in segment.items()}
            progress['combinedResults']=combined
            save(out/'screen-summary.json',dict(results=combined,parallelSegment=segment,
                 inheritedOutput=original['output'],resourceConditionsChanged=True))
        record()
        def play(spec,lane):
            name=label(spec);arm=spec['arm'];folder=out/name/'game'
            assert not (previous/name).exists(), 'Previously attempted seed'
            attempt=dict(spec,label=name,status='running',lane=lane)
            with lock:
                progress['attempts'].append(attempt);progress['active'].append(name);record()
            try:
                execution=parallel.run_logged([python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                    python,ROOT/original['candidates'][arm]['matchRunner'],'--plan',previous/(arm+'-matches.json'),
                    '--opponent','parent','--stage','screen','--seed',spec['seed'],'--color',spec['color'],
                    '--output',folder],out/name,lane,timeout=min(original['screen']['maxGameSeconds'],
                    max(.01,deadline-time.time())),slot_fd=fd)
                attempt.update(**execution,status='completed' if execution['returncode']==0 else 'failed')
                game=None
                if (folder/'summary.json').exists():
                    raw=read(folder/'summary.json')['games'][0]
                    game=dict(arm=arm,stage='screen',**{k:v for k,v in raw.items() if k!='metrics'})
                audit=read(folder/'audit.json') if (folder/'audit.json').exists() else None
                ok=bool(execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
                    and game and game['failure'] is None and audit and audit['passed']
                    and audit['candidateForfeits']==audit['opponentForfeits']==0)
                return dict(spec=spec,lane=lane,ok=ok,game=game)
            except BaseException as error:
                attempt.update(status='failed',error=repr(error));return dict(spec=spec,lane=lane,ok=False,error=repr(error))
            finally:
                with lock:
                    progress['active'].remove(name);record()
        def publish(row):
            with lock:
                if row.get('game'):progress['games'].append(row['game'])
                if not row['ok']:progress['status']='failure; no new admissions; draining active games'
                update_scores();record()
        completed=schedule(remaining,lanes,play,publish)
        save(out/'worker-results.json',completed)
        save(out/'verified-inputs-after.json',verify())
        clean=len(completed)==len(remaining) and all(r['ok'] for r in completed)
        segment_review=None
        if clean:
            segment_review=review(plan);save(out/'segment-review.json',segment_review)
            clean=segment_review['passed'] and segment_review['closedGames']==len(remaining)
        update_scores()
        selection=select(progress['combinedResults'],original['selectionTieOrder']) if clean else dict(selected=None)
        save(out/'gate.json',dict(integrityPassed=bool(clean),results=progress['combinedResults'],**selection,
            inheritedGames=38,newGames=len(progress['games']),attempts=len(completed),
            resourceConditionsChanged=True,parallelWorkers=len(lanes),automaticPromotion=False,
            automaticConfirmation=False,sourceAndBotFlagsChanged=False))
        progress.update(status='completed; no promotion' if clean else 'failed; preserve every attempt',
            partial=not clean,selected=selection['selected']);record()
        assert clean,'Parallel cohort failed integrity; all attempts preserved'


if __name__=='__main__':main()
