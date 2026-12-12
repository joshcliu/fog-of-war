"""Summarize closed replays (including forfeits), separately by clock; pair-level uncertainty."""
from pathlib import Path
import json,random,sys,statistics
from collections import Counter,defaultdict
def read(p):return json.loads(p.read_text())
def summarize(out):
    p=read(out/'protocol.json'); cells=defaultdict(list); branches=defaultdict(Counter)
    examples=[];seen=0; sides=defaultdict(list)
    for spec in p['games']:
        folder=out/spec['id']
        if not (folder/'replay.json').is_file():continue
        r=read(folder/'replay.json');a,b=spec['a'],spec['b'];phase=spec['stage'];cell=(phase,a,b)
        result=r['result'];s=(.5 if result=='1/2-1/2' else float((result=='1-0')==(spec['color']=='white'))) if result!='*' else None
        cells[cell].append((spec['seed'],s,r.get('failedSide'),r['reason']));seen+=1
        for arm in (a,b):
            color=spec['color'] if arm==a else ('white' if spec['color']=='black' else 'black')
            trace=folder/(color+'.jsonl')
            if not trace.exists():continue
            rows=[json.loads(l) for l in trace.read_text().splitlines()];t=branches[(phase,arm)]
            for d in rows:
                bank=d.get('bank',{});searched=d.get('searchUsed',False); t['turns']+=1;t['searches']+=searched
                if bank:
                    t['witnessTurns']+=bool(bank['paths']);t['lateTurns']+=d['ply']>=40;t['lateWitnessTurns']+=d['ply']>=40 and bool(bank['paths'])
                    t['newRootSearchTurns']+=bool(d.get('newRoots') and searched);t['nonemptyNativeSearch']+=bool(d.get('nativeSize') and searched)
                    t['rewindAddedTurns']+=any(int(k)>2 and n>0 for k,n in bank['origins'].items());sides[(phase,arm)].append(d['sidecarSeconds'])
                t['nativeEmpty']+=not d['nativeSize'];t['naturalRecoverSearch']+=bool(not d['nativeSize'] and d.get('newRoots') and searched)
                if len(examples)<6 and d.get('newRoots') and searched and d['ply']>=20: examples.append(dict(game=spec['id'],arm=arm,ply=d['ply'],move=d['move'],roots=d['newRoots'],native=d['nativeSize']))
    results={}
    for k,rows in cells.items():
        by=defaultdict(list)
        for seed,s,*_ in rows:by[seed].append(s)
        paired=[sum(v)/2 for v in by.values() if len(v)==2 and None not in v];ci=None
        if len(paired)>=4:
            rng=random.Random(591711805);d=sorted(statistics.mean(rng.choices(paired,k=len(paired))) for _ in range(5000));ci=[d[125],d[4874]]
        results['/'.join(k)]=dict(completed=len(rows),points=sum(r[1] for r in rows if r[1] is not None),WDL=[sum(r[1]==s for r in rows) for s in (1,.5,0)],failures=sum(bool(r[2]) or r[1] is None for r in rows),pairedInterval=ci,terminal=dict(Counter(r[3] for r in rows)))
    return dict(completed=seen,cells=results,usage={'/'.join(k):dict(v,medianSeconds=statistics.median(sides[k]) if sides[k] else None) for k,v in branches.items()},examples=examples)
if __name__=='__main__': print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
