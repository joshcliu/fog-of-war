"""Check closed replay scores, paired seeds, package contents and actual scheduler use."""
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
JOB='sketch5-v7-group-scheduler-overnight-2026-11-23-v1'
OUT=ROOT/'results'/JOB

def read(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt') as f:return json.load(f)
def sha(path):
    with path.open('rb') as f:return sha256(f.read()).hexdigest()

def run():
    plan=read(OUT/'protocol.json')
    assert plan==read(ROOT/'benchmarks/plans'/(JOB+'.json'))
    result=read(OUT/'result.json')
    model=read(OUT/'model.json')
    sums=Counter(); rewards=Counter()
    for i,case in enumerate(plan['training']):
        raw=(OUT/'fit'/str(i)/'output.txt').read_text().splitlines()
        for line in raw:
            code,feasible,interesting=map(int,line.split());sums[code]+=1536/len(raw);rewards[code]+=(feasible+.5*interesting)*1536/len(raw)
    assert all(abs(sums[i]-v)<1e-6 and abs(rewards[i]-model['rewards'][i])<1e-6 for i,v in enumerate(model['counts']))
    cohort=[tuple(x['opening']) for k in ('training','diagnostic') for x in plan[k]]
    cohort += [tuple(v) for k in ('safety','screen','confirm','field','replication') for v in plan[k+'Openings']]
    assert len(cohort)==len(set(cohort))
    pkgs=read(OUT/'packages.json')
    for name,pkg in pkgs.items():
        archive=OUT/pkg['archive'];assert sha(archive)==pkg['sha256']
        with ZipFile(archive) as z:
            for line in z.read('SHA256SUMS').decode().splitlines():
                h,n=line.split('  ',1);assert sha256(z.read(n)).hexdigest()==h
            assert sha256(z.read('bin/brain')).hexdigest()==sha(OUT/'brain')
            assert ('FOGITOS_GROUP_SCHEDULER="'+name+'"') in z.read('launch.py').decode()
    stages={}; examples=[]
    for stage in ('safety','screen','confirm','field','replication'):
        roster=OUT/(stage+'-roster.json')
        if not roster.exists():continue
        schedule=read(roster);metrics=read(OUT/(stage+'-summary.json'))
        group=defaultdict(list); paired={}
        for s in schedule:
            d=OUT/stage/s['id'];r=read(d/'audited.json');g=read(d/'replay.json.gz')
            assert all(r[k]==v for k,v in s.items())
            pairkey=s['opponent'],s['seed']
            signature=(s['opening'],s['whiteSeed'],s['blackSeed'])
            assert signature==paired.setdefault(pairkey,signature)
            score={'1-0':int(s['color']=='white'),'0-1':int(s['color']=='black'),'1/2-1/2':.5}[g['result']]
            assert score==r['points'] and r['forfeit']==g.get('failedSide')
            seat=int(s['color']=='black'); trace=d/(s['color']+'.jsonl.gz')
            if not trace.exists():assert r['forfeit'];turns=[]
            else:
                with gzip.open(trace,'rt') as f:turns=list(map(json.loads,f))
            frames=g['frames'];active=[]
            for t,frame in zip(turns,frames[1+seat::2]):
                assert t['move']==frame['move']
                if t.get('groupPolicy'):
                    assert t['decisionSource']=='search' and t['groupPreview']>=32 and t['groupFamilies']>0
                    active.append((frame['ply'],t))
            assert len(active)==r['early']
            if stage=='screen' and active and r['arm']=='learned' and all(e['points']!=score for e in examples):
                ply,t=max(active,key=lambda x:x[1]['groupExactSeconds'])
                examples.append(dict(id=s['id'],replay=str((d/'replay.json.gz').relative_to(ROOT)),side=s['color'],points=score,ply=ply,move=t['move'],
                        privateView=frames[ply-1][s['color']],preview=t['groupPreview'],fresh=t.get('freshWorlds'),canonical=t['positions'],
                        exactSeconds=t['groupExactSeconds'],searchSeconds=t['groupEarlySearchSeconds'],endReason=g['reason']))
            group[s['opponent'],s['arm']].append(r)
        entries={}
        for (opp,arm),rs in group.items():
            cell=metrics[opp][arm];assert sum(r['points'] for r in rs)==cell['points'] and len(rs)==cell['games']
            assert all({r['color'] for r in rs if r['seed']==seed}=={'white','black'} for seed in {r['seed'] for r in rs})
            assert cell['early']==sum(r['early'] for r in rs)
            entries[opp+'-'+arm]=dict(points=cell['points'],games=len(rs),wdl=cell['wdl'],forfeits=len(cell['forfeits']),earlyTurns=cell['early'],activeGames=sum(r['early']>0 for r in rs),paired95=cell['pairedScore95'])
        stages[stage]=entries
    return dict(status=result['status'],qualified=result['qualified'],packages=pkgs,disjointOpenings=len(cohort),stages=stages,examples=examples)

if __name__=='__main__':
    r=run()
    text=json.dumps(r,indent=2)+'\n'
    dest=ROOT/'results/local-v7-group-scheduler-overnight-audit-2026-11-23.json'
    if dest.exists():assert dest.read_text()==text
    else:dest.write_text(text)
    print(json.dumps({k:r[k] for k in ('status','qualified','stages')}))
