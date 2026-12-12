"""Partition already played forks by whether the proposed move creates the first threat."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read, save, sha

ID='local-rc1-created-exposure-forks-2026-11-19-v1'
OUT=ROOT/'results'/ID
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
SOURCE=ROOT/'results/sketch5-obscuro-transfer-2026-11-18-v1/source/native'
FORK=ROOT/'results/sketch5-rc1-escape-action-forks-2026-11-19-v1'
DONE=ROOT/'results/sketch5-rc1-escape-action-forks-completion-2026-11-19-v2'
STATS='''
            }else if(line.rfind("created ",0)==0){
                Move risky=parse_move(line.substr(8,line.find(' ',8)-8));
                Move escape=parse_move(line.substr(line.find(' ',8)+1));
                size_t pre=0, post=0, both=0, safe_alt=0;
                for(const State& s:agent.belief.states){
                    const U king=s.pieces[5]&s.colors[s.turn];
                    if(!king)throw std::runtime_error("missing king");
                    const bool was=attacked(s,__builtin_ctzll(king),!s.turn);
                    const bool will=Search::exposed(s,risky);
                    pre+=was;post+=will;both+=(was && will);safe_alt+=Search::exposed(s,escape);
                }
                Metrics m;m.set("pre",pre);m.set("post",post);m.set("both",both);
                m.set("escape",safe_alt);std::cout<<m.json()<<std::endl;
'''


def risk(case, old):
    side=case['side']
    seat=int(side=='black')
    path=ROOT/case['archive']/'replay.json.gz'
    with gzip.open(path,'rt') as f:
        frames=json.load(f)['frames'][:case['boundary']+1]
    lines=[side]
    for t,f in enumerate(frames):
        lines.append('observe '+f[side])
        if t%2==seat:
            lines.append('update '+str(f['clocks'][seat]))
            if t+1<len(frames):
                lines.append('move '+frames[t+1]['move'])
    lines.append('created '+case['risk']+' '+case['escape'])
    args=[str(OUT/'probe'),'--mode','reference','--paper-v2','--capacity','4000000',
          '--overflow-sample','262144','--seed',str(case['seed']),'--worlds','256',
          '--seconds','1','--probe','transfer-replay']
    raw=subprocess.run(args,input='\n'.join(lines)+'\n',capture_output=True,text=True,check=True)
    *updates,last=map(json.loads,raw.stdout.splitlines())
    assert updates[-1]['positions']==case['worlds']==old['worlds'] and not any(u['overflow'] for u in updates)
    assert old['original']==case['risk'] and old['chosen']==case['escape']
    assert last['post']==old['originalExposedWorlds']>0 and last['escape']==0
    assert 0<=last['both']<=min(last['pre'],last['post'])
    return dict(game=case['game'],seed=case['seed'],worlds=case['worlds'],risk=case['risk'],escape=case['escape'],
                pre=last['pre'],post=last['post'],both=last['both'],archive=sha(path))


def summarize(rows):
    if not rows:
        return dict(n=0,seeds=0)
    dif=np.array([r['gain'] for r in rows])
    ids=sorted(set(r['seed'] for r in rows))
    totals=np.array([[sum(r['gain'] for r in rows if r['seed']==s),
                      sum(r['seed']==s for r in rows)] for s in ids])
    rng=np.random.default_rng(1798976201)
    boot=totals[rng.integers(len(ids),size=(4000,len(ids)))].sum(axis=1)
    return dict(n=len(rows),seeds=len(ids),gain=float(dif.mean()),
                interval=np.quantile(boot[:,0]/boot[:,1],[.025,.975]).tolist(),
                nativePoints=sum(r['nativePoints'] for r in rows),escapePoints=sum(r['escapePoints'] for r in rows),
                better=int(sum(dif>0)),worse=int(sum(dif<0)),tied=int(sum(dif==0)))


if __name__=='__main__':
    OUT.mkdir(exist_ok=False)
    code=(SOURCE/'obscuro.cpp').read_text()
    marker='            }else if(line=="risks"){'
    assert code.count(marker)==1
    src=OUT/'probe.cpp'
    src.write_text(code.replace(marker,STATS+marker))
    subprocess.run(['c++','-std=c++17','-O3','-pthread','-I',SOURCE,src,'-o',OUT/'probe'],check=True)
    certificates=read(ROOT/'results/local-rc1-first-escape-exposures-2026-11-19.json')
    assert all(sha(SOURCE/name)==digest for name,digest in certificates['sources'].items())
    certs={r['game']:r for r in certificates['cases']}
    cases=read(FORK/'selection.json')['cases']
    assert len(cases)==54 and len(certs)==len(cases)
    with ThreadPoolExecutor(max_workers=4) as pool:
        forecasts=list(pool.map(risk,cases,[certs[c['game']] for c in cases]))
    save(OUT/'memberships.json',forecasts)
    digest=sha(OUT/'memberships.json')
    evidence=read(ROOT/'results/local-rc1-escape-forks-recount-2026-11-19.json')
    for row in forecasts:
        for branch,key in [('risk','nativePoints'),('escape','escapePoints')]:
            paths=[d/'pairs'/row['game']/branch/'replay.json.gz' for d in [FORK,DONE]]
            path,=[p for p in paths if p.exists()]
            assert sha(path)==evidence['replayHashes'][str(path.relative_to(ROOT))]
            with gzip.open(path,'rt') as f:
                g=json.load(f)
            white=row['game'].endswith('-white')
            assert g['result'] in ('1-0','0-1','1/2-1/2')
            row[key]=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==white)
        row['gain']=row['escapePoints']-row['nativePoints']
    assert sum(r['escapePoints'] for r in forecasts)==20 and sum(r['nativePoints'] for r in forecasts)==26.5
    first=summarize([r for r in forecasts if r['pre']==0])
    report=dict(primary=first,other=summarize([r for r in forecasts if r['pre']>0]),
                noOverlap=summarize([r for r in forecasts if r['both']==0]),
                advance=first['seeds']>=12 and first.get('interval',[-1])[0]>0,memberships=digest,plan=sha(PLAN),
                code=sha(Path(__file__)),binary=sha(OUT/'probe'))
    save(OUT/'matched.json',forecasts)
    save(OUT/'summary.json',report)
    print(report)
