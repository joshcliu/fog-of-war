"""Run outcome-blind forcing-line searches on registered private histories."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.checkpoint_routing.paired_reply import restore,setup
from benchmarks.compute_slot import compute_slot
from benchmarks.forcing_lines.kernel import build,Finder
from benchmarks.submission_composition.study import read,save,sha

def register():
    design=read(HERE/'design.json')
    template=read(ROOT/design['template'])
    folder=ROOT/'results/local-two-check-inputs-2026-11-17-v1'
    folder.mkdir(exist_ok=False)
    used=set()
    inputs=[]
    fixture=None
    for panel,source in design['panels'].items():
        plan=read(ROOT/source)
        for c in sorted(plan['cases'].values(),key=lambda c:c['index']):
            origin=ROOT/plan['discovery']/c['id']
            prefix=read(origin/'prefix.json')
            key=tuple(r['move'] for r in prefix[:8])
            assert len(key)==8 and len(prefix)==c['ply']
            if key in used:
                continue
            used.add(key)
            private=read(origin/(c['side']+'-private.json'))
            assert len(private['observations'])==c['ply']+1 and c['side']==private['side']
            if panel=='development' and c['index']==20:
                from referee import FowBoard,observation
                board=FowBoard()
                for r in prefix:
                    board.push_uci(r['move'])
                assert observation(board,board.turn)==private['observations'][-1]
                fixture=board.fen(en_passant='fen',promoted=True)
            name=folder/f'{len(inputs):03d}.json'
            save(name,dict(panel=panel,origin=c['index'],actions=c['actions'],private=private))
            inputs.append(str(name.relative_to(ROOT)))
    assert fixture is not None
    fixture_path=folder/'calibration-board.json'
    save(fixture_path,dict(fen=fixture,source='known development replay used only by engineering tests'))
    props={k:template[k] for k in ('python','nativePython','parent','resources','branchWallSeconds')}
    pins={k:v for k,v in template['hashes'].items() if k.startswith(('scripts/','benchmarks/','native/','vendor/','research/'))}
    files=[HERE/n for n in ('design.json','kernel.py','oracle.py','search.cpp','study.py','score.py')]
    files.extend([ROOT/'native/belief.cpp',fixture_path,*[ROOT/f for f in inputs]])
    pins.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    remotes={k:v for k,v in template['remoteHashes'].items() if k.startswith(props['parent']+'/')}
    p=dict(**design,**props,inputs=inputs,fixture=str(fixture_path.relative_to(ROOT)),
           output='results/'+design['id'],hashes=pins,remoteHashes=remotes)
    save(ROOT/'benchmarks/plans'/(p['id']+'.json'),p)
    print('cases by panel',Counter(read(ROOT/f)['panel'] for f in inputs))


def qualify(out,p):
    from benchmarks.forcing_lines.oracle import fixtures
    out.mkdir(exist_ok=True)
    lib=out/'forcing.so'
    assert not lib.exists()
    build(lib)
    engine=Finder(lib)
    data=fixtures(engine,read(ROOT/p['fixture'])['fen'])
    save(out/'qualification.json',dict(fixtures=data,librarySha256=sha(lib)))


def decide(p,i,out,local):
    setup(ROOT/p['parent'],local)
    req=read(ROOT/p['inputs'][i])
    view=req['private']['observations'][-1]
    actions=req['actions']
    seed=p['seed']+100*i
    belief,menu=restore(req['private'],seed)
    assert len(set(actions))==2 and set(actions)<=menu
    engine=Finder(out/'forcing.so')
    n=belief.size()
    result=dict(index=i,origin=req['origin'],panel=req['panel'],actions=actions,worlds=n,
                small=0,immediate=0,full=0,reports=[],samples=[],usable=[])
    for draw in (1,2):
        idx=random.Random(seed+draw).sample(range(n),min(n,p['worlds']))
        fens=belief.get_by_index(idx) if idx else []
        result['samples'].append(fens)
    draws=[engine.live(fens,view,actions) for fens in result['samples']]
    result['usable']=list(map(len,draws))
    if not all(draws):
        return dict(result,abstention='no live compatible worlds')
    for action in actions:
        t=time.perf_counter()
        found=engine.search(draws[0],view,action)
        discovered=time.perf_counter()-t
        facts=engine.assess(draws[1],view,action,found['script'])
        result['reports'].append(dict(**found,**facts,discoverySeconds=discovered,totalSeconds=time.perf_counter()-t))
    for arm,field in [('small','smallImmediate'),('immediate','immediate'),('full','shared')]:
        result[arm]=int(result['reports'][1][field]<result['reports'][0][field])
    return result


def run(p,path):
    from benchmarks.correction_returns.study import execution,hardware,verify
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.sketch5_parallel import save as update
    out=ROOT/p['output']
    with compute_slot(p['id']) as fd:
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',p)
        try:
            pins={**p['hashes'],**p['remoteHashes']}
            verify(pins)
            save(out/'pins.json',pins)
            # Use the native environment for chess in the independent qualification.
            import subprocess
            subprocess.run([ROOT/p['nativePython'],'-B',Path(__file__),'--plan',path,'--qualify'],check=True,timeout=180)
            hw=hardware(p)
            save(out/'hardware.json',hw)
            execution.LANES=hw['lanes']
            dataset=list(range(len(p['inputs'])))
            states=[]
            def play(i,lane):
                dest=out/f'case-{i:03d}'
                dest.mkdir()
                cmd=[ROOT/p['nativePython'],'-B',Path(__file__),'--plan',path,'--index',str(i)]
                info=execution.run_logged(cmd,dest/'execution',lane,timeout=p['branchWallSeconds'],slot_fd=fd)
                return dict(index=i,ok=info['returncode']==0)
            def publish(row):
                states.append(row)
                update(out/'progress.json',dict(finished=len(states),failures=sum(not j['ok'] for j in states)))
            anchor=play(0,0)
            publish(anchor)
            assert anchor['ok']
            runs=schedule(dataset[1:],hw['lanes'],play,publish)
            assert len(runs)==len(dataset)-1 and all(r['ok'] for r in runs)
            verify(pins)
            save(out/'sealed.json',{str(i):sha(out/f'case-{i:03d}/choice.json') for i in dataset})
            update(out/'progress.json',dict(stage='completed',positions=len(states),failures=0))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--register',action='store_true')
    parser.add_argument('--local-fixture',action='store_true')
    parser.add_argument('--qualify',action='store_true')
    parser.add_argument('--index',type=int)
    args=parser.parse_args()
    if args.register:
        with compute_slot('register private forcing-line inputs'):
            register()
    else:
        p=read(args.plan)
        if args.local_fixture:
            with compute_slot('local forcing-line oracle and private calibration case'):
                out=ROOT/'results/local-two-check-qualification-2026-11-17-v1'
                qualify(out,p)
                i=next(i for i,f in enumerate(p['inputs']) if (read(ROOT/f)['panel'],read(ROOT/f)['origin'])==('development',20))
                save(out/'choice.json',decide(p,i,out,True))
        elif args.qualify:
            setup(ROOT/p['parent'],False)
            qualify(ROOT/p['output'],p)
        elif args.index is not None:
            out=ROOT/p['output']
            save(out/f'case-{args.index:03d}/choice.json',decide(p,args.index,out,False))
        else:
            run(p,args.plan.resolve())
