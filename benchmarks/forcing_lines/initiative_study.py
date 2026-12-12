"""Scan consecutive private turns for a winning attack, then seal all predictions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.checkpoint_routing.paired_reply import setup
from benchmarks.compute_slot import compute_slot
from benchmarks.forcing_lines.initiative import Initiative,proposals
from benchmarks.submission_composition.study import read,save,sha


def private_inputs(path,side):
    obs=[]
    moves={}
    for event in read(path/'replay.json')['protocol']['events']:
        if event['side']!=side:
            continue
        s=event['text'];ply=event['ply']
        if event['direction']=='input' and len(s)==64:
            assert ply==len(obs)
            obs.append(s)
        elif event['direction']=='output' and s.startswith('move '):
            moves[str(ply)]=s[5:]
    rows=[]
    for line in (path/'candidate.jsonl').read_text().splitlines():
        r=json.loads(line)
        assert moves[str(r['ply'])]==r['move']
        if r['source'] in ('search','search_checkpoint') and r.get('roots'):
            rows.append({k:r[k] for k in ('ply','move','roots')})
    return dict(side=side,observations=obs,ownMoves=moves,rows=rows)


def register():
    design=read(HERE/'initiative_design.json')
    parent=read(ROOT/design['parentPlan'])
    path=ROOT/'results/local-attacking-plans-inputs-2026-11-17-v1'
    path.mkdir(exist_ok=True)
    inputs=[];metadata=[];sourcepins={}
    for panel,study,arm in design['panels']:
        folder=ROOT/'results'/study
        assert (folder/'independent-review.json').exists()
        details=read(folder/'protocol.json')
        for g in sorted(details['games'],key=lambda g:g['id']):
            if g['arm']!=arm or g['stage']!='population':
                continue
            origin=folder/arm/g['id']/'game'
            assert read(origin/'audit.json')['passed']
            f=path/f'{len(inputs):03d}.json'
            evidence=private_inputs(origin,g['color'])
            if f.exists():
                assert read(f)==evidence, f
            else:
                save(f,evidence)
            inputs.append(str(f.relative_to(ROOT)))
            metadata.append(dict(panel=panel,source=str(origin.relative_to(ROOT)),seed=g['seed'],color=g['color'],opponent=g['opponent']))
            for name in ('candidate.jsonl','replay.json','audit.json'):
                sourcepins[str((origin/name).relative_to(ROOT))]=sha(origin/name)
    props={k:parent[k] for k in ('python','nativePython','parent','resources','fixture')}
    pins={k:v for k,v in parent['hashes'].items() if not k.startswith('results/')}
    for f in [*map(lambda k:ROOT/k,inputs),ROOT/parent['fixture'],*HERE.glob('initiative*')]:
        if f.is_file():
            pins[str(f.relative_to(ROOT))]=sha(f)
    remotes={**sourcepins,**parent['remoteHashes']}
    assert set(design).isdisjoint(props)
    p=dict(**design,**props,output='results/'+design['id'],inputs=inputs,metadata=metadata,hashes=pins,remoteHashes=remotes)
    save(ROOT/'benchmarks/plans'/(design['id']+'.json'),p)
    print(Counter(m['panel'] for m in metadata))


def qualify(out,p):
    from referee import FowBoard,observation
    from benchmarks.forcing_lines.oracle import evaluate
    from benchmarks.forcing_lines.kernel import Finder
    out.mkdir(exist_ok=True)
    lib=out/'initiative.so'
    assert not lib.exists()
    subprocess.run(['c++','-std=c++17','-O3','-shared','-fPIC',HERE/'initiative.cpp','-o',lib],check=True)
    original=read(ROOT/p['fixture'])['fen']
    board=FowBoard(original)
    before=observation(board,board.turn)
    board.push_uci('e5c6')
    fen=board.fen(en_passant='fen',promoted=True)
    view=observation(board,board.turn)
    e=Initiative(lib)
    # An uninformed nonforcing move exposes the known attacking opportunity.
    exact=e.plans([fen],view,'d7b8')
    assert exact['candidate']==['e7e1','e8e1'] and exact['witnesses']==[1,0],exact
    ref=exact['candidate']
    assert evaluate([original],'e5c6',ref)['shared']==1
    assert e.evaluate([fen],view,ref)==dict(live=1,wins=1,kingExposures=0)
    assert e.plans([fen],view,ref[0])['control']==ref
    old=Finder(lib)
    assert old.search([original],before,'e5c6')['script']==ref
    save(out/'qualification.json',dict(library=sha(lib),offer=exact,passed=True))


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
            verify(pins);save(out/'pins.json',pins)
            subprocess.run([ROOT/p['nativePython'],'-B',Path(__file__),'--plan',path,'--qualify'],check=True,timeout=180)
            hw=hardware(p);execution.LANES=hw['lanes'];save(out/'hardware.json',hw)
            rows=[]
            def work(i,lane):
                dest=out/f'game-{i:03d}'
                dest.mkdir()
                cmd=[ROOT/p['nativePython'],'-B',Path(__file__),'--plan',path,'--index',str(i)]
                result=execution.run_logged(cmd,dest/'execution',lane,timeout=1000,slot_fd=fd)
                return dict(index=i,ok=result['returncode']==0)
            def record(row):
                rows.append(row)
                update(out/'progress.json',dict(finished=len(rows),failed=sum(not r['ok'] for r in rows)))
            pilot=work(0,0);record(pilot);assert pilot['ok']
            jobs=list(range(1,len(p['inputs'])))
            results=schedule(jobs,hw['lanes'],work,record)
            assert len(jobs)==len(results) and all(r['ok'] for r in results)
            verify(pins)
            save(out/'sealed.json',{str(i):sha(out/f'game-{i:03d}/decisions.json') for i in range(len(rows))})
            update(out/'progress.json',dict(stage='completed',games=len(rows),failures=0))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--register',action='store_true');args.add_argument('--plan',type=Path)
    args.add_argument('--qualify',action='store_true');args.add_argument('--local-fixture',action='store_true')
    args.add_argument('--index',type=int)
    a=args.parse_args()
    if a.register:
        with compute_slot('register private game streams for the attacking planner'):
            register()
    else:
        p=read(a.plan);out=ROOT/p['output']
        if a.local_fixture:
            with compute_slot('check the offensive planner on a Mac before deployment'):
                setup(ROOT/p['parent'],True)
                d=ROOT/'results/local-attacking-plans-qualification-2026-11-17-v1'
                qualify(d,p)
                save(d/'decisions.json',proposals(Initiative(d/'initiative.so'),read(ROOT/p['inputs'][0]),p,0))
        elif a.qualify:
            setup(ROOT/p['parent'],False);qualify(out,p)
        elif a.index is not None:
            setup(ROOT/p['parent'],False)
            result=proposals(Initiative(out/'initiative.so'),read(ROOT/p['inputs'][a.index]),p,a.index)
            save(out/f'game-{a.index:03d}/decisions.json',result)
        else:
            run(p,a.plan.resolve())
