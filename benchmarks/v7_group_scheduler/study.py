"""Train a group scheduler, run timed replay controls, then qualify playable checkpoints."""
import json
import gzip
import os
import queue
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from statistics import mean, median
from unittest.mock import patch
from zipfile import ZipFile
from build import BASE, HERE, ROOT, MODES, PROFILE, engine, field, build, package, package_release
from benchmarks.v7_parent_priority.study import wire

save,read=engine.save,field.read
RIVAL_JOB='sketch5-v7-obscuro-response-field-2026-11-23-v1'
base_command=field.command
BUCKETS=768

def compile_probe(out,weights,stage):
    source=out/(stage+'-probe.cpp')
    old=ROOT/'benchmarks/v7_parent_priority/probe.cpp'
    # Only include helper definitions; no unused renamed main and no alternate decision entry point.
    original=old.read_text().split('int main(int argc,char**argv) {')[0]
    source.write_text('#include "'+str(BASE/'sources/belief.cpp')+'"\n'+original+'\n#include "'+
                      str(HERE/'group.hpp')+'"\n'+weights+'\n'+(HERE/'probe.cpp').read_text())
    binary=out/(stage+'-probe')
    subprocess.run(['c++','-std=c++17','-O3','-Werror=return-type',source,'-o',binary],check=True)
    return binary

def weight_code(values):
    return 'static constexpr double groupWeights[] = {'+','.join(format(v,'.12g') for v in values)+'};\n'

def replays(p,out,lanes):
    pool=queue.Queue()
    for lane in lanes[:16]:pool.put(lane[0])
    def batch(stage,roster,weights):
        binary=compile_probe(out,weights,stage)
        def one(item):
            i,c=item;cpu=pool.get()
            try:
                dest=out/stage/str(i);dest.mkdir(parents=True)
                argv=['taskset','-c',str(cpu),'prlimit','--as=6442450944','--',binary,stage,c['side'],str(c['seed']),str(p['probeSeed']+i)]
                proc=subprocess.run(argv,input=wire(c,stage=='fit'),capture_output=True,text=True,timeout=600)
                (dest/'output.txt').write_text(proc.stdout);(dest/'stderr.txt').write_text(proc.stderr)
                if proc.returncode:raise RuntimeError(f'{stage} case {i} failed: {proc.stderr[-900:]}')
                rows=[line.split() for line in proc.stdout.splitlines()]
                if stage=='fit':
                    assert 0<len(rows)<=1536 and all(len(r)==3 for r in rows)
                    return [[int(v) for v in r] for r in rows]
                keys=('mode','surveyed','expanded','groups','boards','elapsed','first','placement','threat','nextAlive','nextPlacement','nextThreat')
                table={}
                for row in rows:
                    d={k:float(v) if k in ('elapsed','first') else int(v) for k,v in zip(keys,row,strict=True)}
                    table[MODES[d['mode']]]=d
                assert set(table)==set(MODES)
                save(dest/'audit.json',dict(case=c,arms=table))
                return table
            finally:pool.put(cpu)
        with ThreadPoolExecutor(max_workers=pool.qsize()) as threads:return list(threads.map(one,enumerate(roster)))
    train=batch('fit',p['training'],weight_code([1]*BUCKETS))
    # Equal weight per originating decision. Smooth rare explanation types towards global prevalence.
    counts=[0.]*BUCKETS;reward=[0.]*BUCKETS
    for origin in train:
        unit=1536/len(origin)
        for bucket,survives,tactical in origin:
            assert 0<=bucket<BUCKETS and 0<=tactical<=survives<=1
            counts[bucket]+=unit;reward[bucket]+=unit*(survives+.5*tactical)
    avg=sum(reward)/sum(counts)
    weights=[max(.05,(v+64*avg)/(n+64)) for n,v in zip(counts,reward)]
    code=weight_code(weights)
    save(out/'model.json',dict(originCount=len(train),examples=sum(map(len,train)),counts=counts,rewards=reward,weights=weights))
    (out/'model.hpp').write_text(code)
    tests=batch('diagnostic',p['diagnostic'],code)
    metrics={}
    for mode in MODES:
        rows=[t[mode] for t in tests]
        metrics[mode]={k:sum(r[k] for r in rows) for k in ('nextAlive','placement','nextPlacement','threat','nextThreat')}
        metrics[mode].update(eligible=sum(r['boards']>=32 for r in rows),medianExpanded=median(r['expanded'] for r in rows),
            p95Seconds=sorted(r['elapsed'] for r in rows)[int(.95*(len(rows)-1))],
            medianFirstSeconds=median([r['first'] for r in rows if r['first']>=0] or [-1]))
    eligible=[m for m in MODES if metrics[m]['eligible']>=len(tests)/2 and metrics[m]['p95Seconds']<=.030
            and all(metrics[m][k]>=metrics['uniform'][k]-2 for k in ('nextAlive','threat','nextThreat'))]
    save(out/'diagnostic.json',dict(cases=len(tests),metrics=metrics,eligible=eligible,model=engine.digest(out/'model.hpp')))
    return code,eligible

def actor(p,s,side,out,dest):
    if s['color']!=side or s['arm']=='ordinary':
        return base_command(dict(p,id=RIVAL_JOB),s,side,ROOT/'results'/RIVAL_JOB,dest)
    assert s['arm'] in MODES
    a=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],out/'brain',tactical=True)
    return [a[0],PROFILE+'='+s['arm'],*a[1:],'--laboratory']

def play(p,dest):
    with patch.object(field,'command',actor):field.play(p,dest)
    r=read(dest/'audited.json');side=r['color']
    if (dest/(side+'.jsonl.gz')).exists():
        with gzip.open(dest/(side+'.jsonl.gz'),'rt') as f:
            turns=[v for v in map(json.loads,f) if v['decisionSource']!='prefix']
    else:
        assert r['forfeit']
        turns=[]
    measured=[t for t in turns if 'beliefSeconds' in t]
    if r['arm'] in MODES:
        assert all(t['groupMode']==MODES.index(r['arm']) for t in measured)
    else:assert all('groupMode' not in t for t in measured)
    active=[t for t in measured if t.get('groupPolicy')]
    r.update(early=len(active),attempts=sum(t.get('groupFamilies',0)>0 for t in measured),
             surveySeconds=sum(t.get('groupSurveySeconds',0) for t in measured),
             overlapUpperBound=sum(min(t['groupExactSeconds'],t['groupEarlySearchSeconds']) for t in active),
             freshOnEarly=sum(t.get('freshWorlds',0) for t in active))
    save(dest/'audited.json',r)

def roster(p,stage,arms):
    rivals=p['fieldOpponents'] if stage in ('field','replication') else ['v7']
    for i,line in enumerate(p[stage+'Openings']):
        seed=p[stage+'Seed']+i
        for opp in rivals:
            for arm in arms:
                for side in field.SIDES:
                    yield dict(id=f'{opp}-{seed}-{arm}-{side}',stage=stage,seed=seed,opening=line,arm=arm,color=side,opponent=opp,
                        whiteSeed=seed+100000*(i%2),blackSeed=seed+100000*(1-i%2))

def interval(x,seed):
    import numpy as np
    y=np.random.default_rng(seed).choice(x,(10000,len(x))).mean(1)
    return np.percentile(y,[2.5,97.5]).tolist()

def describe(rows,p):
    groups={}
    for opp in sorted({r['opponent'] for r in rows}):
        byarm={}
        for a in sorted({r['arm'] for r in rows}):
            rr=[r for r in rows if r['opponent']==opp and r['arm']==a]
            pairs={}
            for r in rr:pairs.setdefault(r['seed'],{})[r['color']]=r['points']
            assert all(set(pair)==set(field.SIDES) for pair in pairs.values())
            vals=[mean(v.values()) for k,v in sorted(pairs.items())]
            byarm[a]=dict(games=len(rr),points=sum(r['points'] for r in rr),pairedScore95=interval(vals,p['bootstrapSeed']),
                forfeits=[r['id'] for r in rr if r['forfeit']],early=sum(r['early'] for r in rr),byColor={s:sum(r['points'] for r in rr if r['color']==s) for s in field.SIDES},
                wdl={k:sum(r['points']==v for r in rr) for k,v in [('win',1),('draw',.5),('loss',0)]},
                scoresByOpening=vals,overlapUpperBound=sum(r['overlapUpperBound'] for r in rr))
        groups[opp]=byarm
    return groups

def validate_archive(out,path,p):
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work=Path(tmp)
        with ZipFile(path) as z:z.extractall(work)
        subprocess.run(['bash','build.sh'],cwd=work,stdout=subprocess.DEVNULL,check=True)
        evidence={}
        for side in field.SIDES:
            log=out/(path.stem+'-'+side+'.jsonl')
            a=['bash',str(work/'run.sh'),'--seed',str(p['probeSeed']),'--metrics',str(log)]
            b=[sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed',str(p['probeSeed']+1)]
            game=field.ref.run_match(*( [a,b] if side=='white' else [b,a]),base=180,increment=2,max_plies=6,match_id=path.stem+side)
            if game.get('failedSide'):raise RuntimeError('Package wire failure '+str(game.get('privateDiagnostics',{}))[-500:])
            turns=list(map(json.loads,log.read_text().splitlines()))
            assert len(turns)>=2 and all(t.get('groupMode')==MODES.index(path.stem.split('-')[-2]) for t in turns if 'beliefSeconds' in t)
            assert any('groupMode' in t for t in turns)
            evidence[side]=len(turns)
        return evidence

def run(p,path):
    for f,h in (p['hashes']|p['remoteHashes']).items():assert engine.digest(ROOT/f)==h,f
    out=ROOT/p['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',p)
    alloc=field.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    lanes=field.bank.shared.bounded.LANES=alloc['lanes'];save(out/'allocation.json',alloc)
    code,eligible=replays(p,out,lanes); print('Replay diagnostic eligible:',eligible,flush=True)
    buildReceipt=build(out,code);save(out/'build.json',buildReceipt)
    def isolated(i):
        d=out/'isolation'/str(i);d.mkdir(parents=True)
        return field.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--lane',d],d/'worker',i,timeout=120)['returncode']==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:assert all(list(pool.map(isolated,range(len(lanes)))))
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    for side in field.SIDES:
        d=out/'parity'/side;d.mkdir(parents=True)
        save(d/'result.json',field.jobs.probe(p,d,dict(stage='parity',white=side=='white',seed=p['probeSeed'])))
    # Save a deployable, versioned research artifact even if no candidate wins its games.
    packages={}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        base=Path(tmp)/'parent.zip';package_release.build(base)
        for mode in set(eligible)|{'learned'}:
            pkg=package(base,out,mode);pkg['wire']=validate_archive(out,out/pkg['archive'],p);packages[mode]=pkg
    save(out/'packages.json',packages)
    def stage(name,arms):
        scheduled=list(roster(p,name,arms))
        expected={s['id']:s for s in scheduled}
        with patch.object(field.jobs,'__file__',__file__): rows=field.jobs.execute(p,path,name,scheduled,lanes)
        assert len(rows)==len(expected)==len(set(r['id'] for r in rows))
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        assert engine.digest(out/'brain')==buildReceipt['brain']
        desc=describe(rows,p);save(out/(name+'-summary.json'),desc)
        print(name,len(rows),{opp:{a:(b['points'],b['games']) for a,b in arms.items()} for opp,arms in desc.items()},flush=True)
        return desc
    def close(reason,winner=None,verified=False):
        save(out/'result.json',dict(status=reason,qualified=verified,selected=winner,packages=packages,incumbent='submitted v7'))
    if not eligible:return close('Replay availability, clock or coverage gate failed')
    safety=stage('safety',eligible)['v7']; eligible=[m for m in eligible if not safety[m]['forfeits'] and safety[m]['early']>0]
    if not eligible:return close('Live safety gate failed')
    screen=stage('screen',eligible)['v7']
    qualified=[m for m in eligible if not screen[m]['forfeits'] and screen[m]['early']>0 and screen[m]['points']>=30]
    if not qualified:return close('No challenger met 30/50 against v7')
    winner=max(qualified,key=lambda m:(screen[m]['points'],MODES.index(m)))
    save(out/'locked.json',packages[winner])
    confirmation=stage('confirm',[winner])['v7'][winner]
    if confirmation['points']<60 or confirmation['pairedScore95'][0]<=.5 or confirmation['forfeits']:
        return close('Fresh confirmation gate failed',winner)
    for phase in ('field','replication'):
        rr=stage(phase,['ordinary',winner]); diffs=[]
        for opp,arms in rr.items():
            diffs.append([x-y for x,y in zip(arms[winner]['scoresByOpening'],arms['ordinary']['scoresByOpening'],strict=True)])
        values=[mean(v) for v in zip(*diffs)]
        bounds=interval(values,p['bootstrapSeed'])
        save(out/(phase+'-paired.json'),dict(delta=mean(values),paired95=bounds,byOpponent=dict(zip(rr,map(mean,diffs)))))
        if min(map(mean,diffs))<0 or bounds[0]<=0 or any(v['forfeits'] for sides in rr.values() for v in sides.values()):
            return close('Paired '+phase+' gate failed',winner)
    close('Qualified research checkpoint across two fresh opponent fields',winner,True)

if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(p['id']):run(p,path)
    elif sys.argv[2]=='--lane':
        with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:play(p,Path(sys.argv[2]))
