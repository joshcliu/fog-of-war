"""Measure the best reply available to an opponent who sees only its private history."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock.study import save,sha
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.player import wire


def read(path):
    return json.loads(path.read_text())


def build(p,out):
    src=out/'sources';src.mkdir()
    parent=ROOT/p['parent']
    for name,h in read(parent/'build.json')['sources'].items():
        assert sha(parent/'sources'/name)==h
        shutil.copyfile(parent/'sources'/name,src/name)
    shutil.copyfile(HERE/'snapshot.inc',src/'snapshot.inc')
    path=src/'search.hpp'
    code=replace(path.read_text(),'    bool king_sampling=false;',
        '    bool snapshot_concealment=false;\n#include "snapshot.inc"\n    bool king_sampling=false;')
    anchor='m.fields["strategy"]=strategy.json();return'
    code=replace(code,anchor,'if(snapshot_concealment)m.fields["concealment"]=concealment_snapshot(history,choice).json();\n        '+anchor)
    path.write_text(code)
    path=src/'brain.cpp';anchor='                        int rounds=prefix?4:opt.rounds;'
    path.write_text(replace(path.read_text(),anchor,
        '                        bot->search->snapshot_concealment=seq==std::stoull(std::getenv("FOW_CONCEALMENT_TURN"));\n'+anchor))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    save(out/'build.json',dict(binary=sha(out/'brain'),sources={f.name:sha(f) for f in src.iterdir()}))


def select(p):
    cases=[]
    for panel,directory in p['panels'].items():
        ranked={'white':[],'black':[]}
        for f in sorted((ROOT/directory/'match').glob('*/spec.json')):
            d=f.parent;spec=read(f);rc=read(d/'receipt.json')
            for seat,cmd in enumerate(rc['commands']):
                if '--brain' not in cmd or not cmd[cmd.index('--brain')+1].endswith('/'+p['parent']+'/brain'):continue
                side=('white','black')[seat]
                with gzip.open(d/(side+'.jsonl.gz'),'rt') as stream:rs=list(map(json.loads,stream))
                choices=[]
                for i,row in enumerate(rs):
                    if row['decisionSource']!='search' or row['overflowUpdates'] or row['bank']<15:break
                    if 4<=i<=24 and 8<=row['positions']<=8192 and row['offPathWorlds']>0:
                        rank=hashlib.sha256(f'concealment-replies/v1/{panel}/{d.name}/{i}'.encode()).hexdigest()
                        choices.append((rank,i))
                if choices:
                    rank,turn=min(choices)
                    ranked[side].append(dict(rank=rank,panel=panel,id=d.name,side=side,turn=turn,seed=spec['seed'],
                        nativeSeed=int(cmd[cmd.index('--seed')+1]),directory=str(d.relative_to(ROOT))))
        used=set()
        for side in ('white','black'):
            picked=[]
            for c in sorted(ranked[side],key=lambda c:c['rank']):
                if c['seed'] in used:continue
                picked.append(c);used.add(c['seed'])
                if len(picked)==6:break
            assert len(picked)==6
            cases+=picked
    assert len(cases)==24 and len({c['seed'] for c in cases})==24
    return cases


def grade(group,side):
    focal=side=='white'
    worlds=group['worlds']
    scored=[]; menus=[]; kings={}
    for fen,row in worlds.items():
        board=referee.FowBoard(fen)
        assert board.turn!=focal and referee.observation(board,board.turn)==group['view']
        menus.append({m.uci() for m in referee.fow_moves(board)})
        assert set(row['values'])==menus[-1] and 0<=row['published']<=row['mass']+1.e-9
        for move,score in row['values'].items():
            assert -1.0000001<=score<=1.0000001
        scored.append((fen,row['mass'],row['values']))
        kings[fen]=board.king(focal)
    assert all(menu==menus[0] for menu in menus) and len(scored)>1
    total=sum(m for _,m,_ in scored)
    assert abs(total-group['mass'])<1.e-7
    def best(rows):
        menu=sorted(menus[0])
        return min((sum(m*v[a] for _,m,v in rows),a) for a in menu)
    shared,move=best(scored)
    king=sum(best([r for r in scored if kings[r[0]]==k])[0] for k in set(kings.values()))
    oracle=sum(m*min(v.values()) for _,m,v in scored)
    assert shared+1.e-8>=king and king+1.e-8>=oracle
    return dict(mass=total,advantage=shared-oracle,kingAdvantage=shared-king,
                published=sum(r['published'] for r in worlds.values()),sharedReply=move,
                bestWorldReplies=sorted({min((s,a) for a,s in v.items())[1] for _,_,v in scored}))


def one(p,c,out):
    d=ROOT/c['directory'];side=c['side'];seat=int(side=='black')
    with gzip.open(d/'replay.json.gz','rt') as f:frames=json.load(f)['frames']
    with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:trace=list(map(json.loads,f))
    env=dict(os.environ,FOW_CONCEALMENT_TURN=str(c['turn']+1))
    cmd=[out/'brain','candidate',side[0],str(c['nativeSeed']),ROOT/p['stockfish'],'0']
    last=-1;actual='-';prior=[];target=None
    with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as brain:
        assert brain.stdout.readline().strip()==b'READY'
        for i in range(c['turn']+1):
            ply=2*i+seat;bank=trace[i]['bank']
            brain.stdin.write(wire(i+1,actual,'-',bank,time.monotonic()+bank-min(2.,bank*.25),[f[side] for f in frames[last+1:ply+1]]))
            brain.stdin.flush()
            row=json.loads(brain.stdout.readline())
            assert row['positions']==trace[i]['positions'] and not row['overflowUpdates'] and not row['empty']
            if row['choice']=='-':
                # The historical private transcript is valid but this timed replica failed to complete work.
                break
            if i==c['turn']:
                assert 'concealment' in row
                target=row;break
            assert 'concealment' not in row
            actual=frames[ply+1]['move']
            assert actual==trace[i]['move']
            last=ply
            prior.append(dict(roots=row['rootWorlds'],off=row['offPathWorlds'],iterations=row['iterations']))
        brain.stdin.close();assert brain.wait(timeout=15)==0
    result=dict(case=c,measured=target is not None,prefix=prior)
    if target is not None:
        s=target['concealment']; grades={k:grade(g,side) for k,g in s['selected'].items()}
        assert 0<s['total']<=1.000001 and s['ambiguousMass']+s['terminalMass']<=s['total']+1.e-8
        measured=sum(g['mass'] for g in grades.values());gain=sum(g['advantage'] for g in grades.values())
        king=sum(g['kingAdvantage'] for g in grades.values())
        assert measured<=s['ambiguousMass']+1.e-8
        result.update(archiveOffPath=trace[c['turn']]['offPathWorlds'],timedOffPath=target['offPathWorlds'],
            groups=grades,decision=target,coveredMass=measured/s['total'],lowerBound=gain/s['total'],kingLowerBound=king/s['total'],
            publishedConflict=any(g['published']>0 and g['advantage']>1.e-6 for g in grades.values()))
    save(out/(c['panel']+'-'+c['id']+'.json'),result)
    return result


def main(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False)
    for name,digest in p['hashes'].items():assert sha(ROOT/name)==digest,name
    cases=select(p);save(out/'selection.json',cases);save(out/'protocol.json',p)
    build(p,out)
    with ThreadPoolExecutor(max_workers=p['workers']) as pool:
        rows=list(pool.map(lambda c:one(p,c,out),cases))
    by={}
    for panel in p['panels']:
        group=[r for r in rows if r['case']['panel']==panel]
        by[panel]=dict(selected=len(group),measured=sum(r['measured'] for r in group),
            ordinaryOffPath=sum(r.get('timedOffPath',0)>0 for r in group),
            substantial=sum(r.get('lowerBound',0)>=.01 for r in group),
            publishedConflict=sum(r.get('publishedConflict',False) for r in group),
            meanLowerBound=sum(r.get('lowerBound',0) for r in group)/len(group))
    gate=(sum(g['substantial'] for g in by.values())>=6 and all(g['substantial']>=1 for g in by.values()) and
          sum(g['publishedConflict'] for g in by.values())>=4 and all(g['measured']==12 for g in by.values()))
    save(out/'summary.json',dict(panels=by,authorizePairedExpansion=gate))
    print(by,gate)


if __name__=='__main__':main(Path(sys.argv[1]))
