"""Measure the narrower and wider compiled solver on identical archived private turns."""
from pathlib import Path
import concurrent.futures
import json
import os
import statistics
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import sha,read,save,unpack


def case_from(plan,spec,folder):
    origin=ROOT/spec['folder']
    metrics=origin/'candidate.jsonl'
    replay=origin/'replay.json'
    assert sha(metrics)==spec['trace'] and sha(replay)==spec['replay']
    rows=map(json.loads,metrics.read_text().splitlines())
    r=next((r for r in rows if r['ply']>=16 and r['enumerationComplete']
            and 65<=r['currentWorlds']<=12000 and r['inputClockSeconds']>45),None)
    if r is None:
        return None
    fs=read(replay)['frames']
    side=spec['side']
    ply=r['ply']
    clock=fs[ply]['clocks'][int(side=='black')]
    assert abs(clock-r['inputClockSeconds'])<.02
    return dict(side=side,observations=[f[side] for f in fs[:ply+1]],ply=ply,seed=spec['seed'],
                ownMoves={str(i):fs[i+1]['move'] for i in range(ply) if i%2==int(side=='black')},clock=clock)


def task(i,plan,out,lanes):
    spec=plan['cases'][i]
    dst=out/f'case-{i:02}'
    dst.mkdir()
    case=case_from(plan,spec,dst)
    if case is None:
        return dict(index=i,status='no qualifying source decision')
    save(dst/'private.json',case)
    modes=['release32','compiled32','compiled64']
    results={}
    for mode in modes[i%3:]+modes[:i%3]:
        payload=out/('parent' if mode=='release32' else 'candidate')
        result=dst/(mode+'.json')
        command=['taskset','-c',','.join(map(str,lanes[i%len(lanes)])),str(ROOT/plan['python']),'-I','-S','-B',
                 str(Path(__file__).with_name('width_actor.py')),str(payload),str(dst/'private.json'),mode,str(result)]
        with (dst/(mode+'.log')).open('x') as log:
            subprocess.run(command,cwd=ROOT,stdout=log,stderr=log,check=True,timeout=200)
        results[mode]=read(result)
        assert results[mode]['loadedNative']==plan['native']['parent' if mode=='release32' else 'candidate']
    if any(r['status']!='played' for r in results.values()):
        return dict(index=i,status='ineligible rebuild',states={k:v['status'] for k,v in results.items()})
    a,b,c=[results[m] for m in modes]
    assert len({(r['digest'],r['size'],tuple(r['menu'])) for r in results.values()})==1
    assert a['roots']==b['roots']
    assert all(r['error'] is None and r['source']=='search' and r['elapsed']<case['clock'] and r['iterations']>0
               and r['uci']['restarts']==0 and r['uci']['hardKills']==0 for r in results.values())
    return dict(index=i,opponent=spec['opponent'],status='played',ply=case['ply'],size=a['size'],
                expanded=c['widened'],distinct=len(set(c['roots'])),workRatio=c['iterations']/a['iterations'],
                treeRatio=c['nodes']/max(1,a['nodes']),compiledWorkRatio=b['iterations']/a['iterations'],
                moves=[r['move'] for r in (a,b,c)],iterations=[r['iterations'] for r in (a,b,c)],
                nodes=[r['nodes'] for r in (a,b,c)],seconds=[r['elapsed'] for r in (a,b,c)])


def main(plan):
    with compute_slot(plan['id']):
        out=ROOT/plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        def verify():
            for k,h in plan['hashes'].items():
                assert sha(ROOT/k)==h,k
        verify()
        for label in ('parent','candidate'):
            pack=plan['archives'][label]
            unpack(ROOT/pack['archive'],out/label,pack['sha256'])
        # This profile is a bounded four-thread lock owner; actors receive one
        # disjoint physical core each, from the paired SMT threads in its mask.
        cpus=sorted(os.sched_getaffinity(0))
        lanes=[]
        for cpu in cpus:
            siblings=(Path('/sys/devices/system/cpu')/f'cpu{cpu}'/'topology/thread_siblings_list').read_text().strip()
            members=[v for v in cpus if (Path('/sys/devices/system/cpu')/f'cpu{v}'/'topology/thread_siblings_list').read_text().strip()==siblings]
            if cpu==members[0]:
                lanes.append(members)
        assert lanes
        save(out/'hardware.json',dict(cpus=cpus,lanes=lanes))
        rows=[]
        # Each executor owns a lane for the duration of every three-way comparison.
        def lane_run(lane):
            return [task(i,plan,out,lanes) for i in range(lane,len(plan['cases']),len(lanes))]
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                for group in pool.map(lane_run,range(len(lanes))):
                    rows.extend(group)
            rows.sort(key=lambda r:r['index'])
            ok=[r for r in rows if r['status']=='played']
            median=lambda x:statistics.median(x) if x else None
            ratio=median([r['workRatio'] for r in ok]);nodes=median([r['treeRatio'] for r in ok])
            by={key:median([r['workRatio'] for r in ok if r['opponent']==key]) for key in ('auxiliary','misty-opening')}
            wide=sum(r['expanded'] and r['distinct']>=56 for r in ok)
            passed=len(ok)>=12 and wide>=10 and ratio>=.9 and nodes>=1.2 and all(x is not None and x>=.75 for x in by.values())
            verify()
            save(out/'gate.json',dict(passed=passed,eligible=len(ok),widened=wide,medianIterations=ratio,
                 medianNodes=nodes,workByOpponent=by,rows=rows))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)))
            raise


if __name__=='__main__':
    main(read(Path(sys.argv[-1])))
