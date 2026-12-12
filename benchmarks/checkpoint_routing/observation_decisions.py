"""Independent Linux comparison of two root distributions at equal search work."""
from pathlib import Path
import argparse
import json
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.checkpoint_routing.paired_reply import restore, setup, solve


def register(design):
    base = read(ROOT/design['base'])
    source = read(ROOT/design['source'])
    dev = read(ROOT/base['origins'])
    def opening(plan,case):
        prefix = read(ROOT/plan['discovery']/case['id']/'prefix.json')
        return tuple(p['move'] for p in prefix[:8])
    used = {opening(dev,c) for c in dev['cases'].values()}
    path = ROOT/'results'/'local-observation-decisions-inputs-2026-11-17-v1'
    path.mkdir(exist_ok=False)
    inputs = []
    for c in sorted(source['cases'].values(), key=lambda c:c['index']):
        first = opening(source,c)
        if first in used:
            continue
        used.add(first)
        h = read(ROOT/source['discovery']/c['id']/(c['side']+'-private.json'))
        assert len(h['observations'])==c['ply']+1
        f = path/f"{len(inputs):03d}.json"
        save(f,dict(origin=c['index'],private=h,actions=c['actions']))
        inputs.append(str(f.relative_to(ROOT)))
    assert len(inputs)==37
    protocol = {k:base[k] for k in ('python','nativePython','parent','resources','iterations','expansionCap','branchWallSeconds')}
    hashes = {k:v for k,v in base['hashes'].items() if not k.startswith('results/')}
    for f in [*map(lambda n:ROOT/n,inputs),Path(__file__),ROOT/design['base'],Path(__file__).with_name('observation_roots.py'),
              Path(__file__).with_name('observation_decision_design.json'),Path(__file__).with_name('score_observation_decisions.py')]:
        hashes[str(f.relative_to(ROOT))] = sha(f)
    remote = dict(base['remoteHashes'])
    for name in ('balanced_roots.py','private_king_census.py'):
        f = ROOT/design['samplerPackage']/name
        remote[str(f.relative_to(ROOT))] = sha(f)
    return dict(**design,**protocol,output='results/'+design['id'],inputs=inputs,hashes=hashes,remoteHashes=remote)


def decide(p,index,local):
    sys.path.append(str(ROOT/p['samplerPackage']))
    fish = setup(ROOT/p['parent'],local)
    from benchmarks.checkpoint_routing.observation_roots import view_pair
    from balanced_roots import select_indices
    from referee import FowBoard, observation, fow_moves
    request = read(ROOT/p['inputs'][index])
    side = request['private']['side']=='white'
    actions = request['actions']
    assert len(set(actions))==2
    seed = p['seed']+index*100
    belief,legal = restore(request['private'],seed)
    n = belief.size()
    result = dict(index=index,origin=request['origin'],worlds=n,actions=actions,picks=[0,0],cells={})
    if not n or not set(actions)<=legal:
        return dict(result,abstain='empty or inconsistent private support')
    count=min(n,32)
    m=min(n,256)//count*count
    start=time.perf_counter()
    fens=belief.get_by_index(random.Random(seed+1).sample(range(n),m))
    primary=random.Random(seed+2).randrange(2)
    views=[]
    for fen in fens:
        board=FowBoard(fen)
        if board.turn!=side or observation(board,side)!=request['private']['observations'][-1] or {m.uci() for m in fow_moves(board)}!=legal:
            return dict(result,abstain='inconsistent proposal world')
        pair=view_pair(board,actions)
        views.append((pair[primary],pair[1-primary]))
    ordered=select_indices(views,count,random.Random(seed+3).randrange(m//count))
    uniform=random.Random(seed+4).sample(range(m),count)
    result['proposalSecondsIncludingChecks']=time.perf_counter()-start
    result['overlap']=len(set(uniform)&set(ordered))
    result['roots']=count
    selected=[sorted(fens[i] for i in indices) for indices in (uniform,ordered)]
    for key,worlds in zip(('uniform','ordered'),selected):
        result['cells'][key]=solve(worlds,side,actions,seed+5,p,fish,'ordinary')
    result['picks']=[v['pick'] for v in result['cells'].values()]
    if selected[0]==selected[1]:
        assert result['cells']['uniform']['checksum']==result['cells']['ordered']['checksum']
    if index==0:
        raw=solve(selected[0],side,actions,seed+5,p,fish,'raw')
        repeat=solve(selected[0],side,actions,seed+5,p,fish,'ordinary')
        assert raw['checksum']==repeat['checksum']==result['cells']['uniform']['checksum']
        result['anchorExact']=True
    result['rootSamples']=selected
    return result


def stage(p,plan_path):
    from benchmarks.correction_returns.study import execution,hardware,verify
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.sketch5_parallel import save as update
    output=ROOT/p['output']
    with compute_slot(p['id']) as fd:
        output.mkdir(exist_ok=False)
        save(output/'protocol.json',p)
        try:
            pins={**p['hashes'],**p['remoteHashes']}
            verify(pins)
            save(output/'pins.json',pins)
            hw=hardware(p)
            save(output/'hardware.json',hw)
            execution.LANES=hw['lanes']
            completed=[]
            def run(i,lane):
                folder=output/f'case-{i:03d}'
                folder.mkdir()
                args=[ROOT/p['nativePython'],'-B',Path(__file__),'--plan',plan_path,'--index',str(i)]
                info=execution.run_logged(args,folder/'execution',lane,timeout=p['branchWallSeconds'],slot_fd=fd)
                return dict(index=i,ok=info['returncode']==0)
            def publish(row):
                completed.append(row)
                update(output/'progress.json',dict(finished=len(completed),failed=sum(not c['ok'] for c in completed)))
            pilot=run(0,0)
            publish(pilot)
            assert pilot['ok'] and read(output/'case-000/choice.json').get('anchorExact')
            jobs=list(range(1,len(p['inputs'])))
            work=schedule(jobs,hw['lanes'],run,publish)
            assert len(work)==len(jobs) and all(j['ok'] for j in work)
            verify(pins)
            save(output/'choices-sealed.json',{str(i):sha(output/f'case-{i:03d}/choice.json') for i in range(len(jobs)+1)})
            update(output/'progress.json',dict(stage='completed',positions=len(completed),failures=0))
        except BaseException as exc:
            save(output/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--register',action='store_true')
    parser.add_argument('--index',type=int)
    parser.add_argument('--local',action='store_true')
    args=parser.parse_args()
    if args.register:
        with compute_slot('seal 37 independent opening families for observation-root decisions'):
            p=register(read(Path(__file__).with_name('observation_decision_design.json')))
            save(ROOT/'benchmarks/plans'/(p['id']+'.json'),p)
    else:
        p=read(args.plan)
        if args.index is None:
            stage(p,args.plan.resolve())
        elif args.local:
            with compute_slot('local parity of observation-root decision at the first private position'):
                r=decide(p,args.index,True)
                assert r['anchorExact']
                save(ROOT/'results/local-observation-decisions-anchor-2026-11-17-v1/choice.json',r)
        else:
            r=decide(p,args.index,False)
            save(ROOT/p['output']/f'case-{args.index:03d}/choice.json',r)
