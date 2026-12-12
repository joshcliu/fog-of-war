"""Measure which native games and losses a private decision rule can reach."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from benchmarks.v7_opening_best_response import black_exact_reply as preparation
from benchmarks.v7_target_structure import twin_histories as archive

ROOT=archive.ROOT
OUT=ROOT/'results/local-v7-policy-opportunity-budget-2026-11-27.json'
SIDES=('white','black')
FLAGS=('whiteTable','blackGambit','eitherOpening','singletonAfterOpening','depleted','openingOrSingleton')
VALUES={'1-0':1.,'0-1':0.,'1/2-1/2':.5}


def score(rows,flag):
    cells={s:{'reached':0,'ordinary':0.,'pointsAvailable':0.,'seats':0} for s in SIDES}
    for row in rows:
        r=cells[row['side']]
        r['seats']+=1
        r['ordinary']+=row['points']
        if row['at'][flag]:
            r['reached']+=1
            r['pointsAvailable']+=1-row['points']
    n=sum(r['seats'] for r in cells.values())
    available=sum(r['pointsAvailable'] for r in cells.values())
    return dict(colors=cells,headroom=available,oraclePoints=sum(r['ordinary'] for r in cells.values())+available,
                oracleFraction=(sum(r['ordinary'] for r in cells.values())+available)/n)


def run():
    audit=json.loads(archive.OUTPUT.read_bytes())
    prep=json.loads(preparation.PLAN.read_bytes())
    tablefile=preparation.base.OUT/'policy.json'
    table=json.loads(tablefile.read_bytes())
    rows=[]
    missing=0
    for block in audit['blocks']:
        if block['prefix']:
            continue
        folder=ROOT/'results'/block['source']/'direct'
        for variant in SIDES:
            path=folder/f"direct-v7-{block['seed']}-v7-{variant}"
            def checked(name):
                f=path/name
                assert archive.digest(f)==audit['pins'][str(f.relative_to(ROOT))]
                return f
            with gzip.open(checked('replay.json.gz')) as f:
                game=json.load(f)
            assert game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
            assert game['white']==game['black']=='v7'
            assert game['result'] in VALUES and game['result']==block['results'][SIDES.index(variant)]
            for seat,side in enumerate(SIDES):
                with gzip.open(checked(side+'.jsonl.gz')) as f:
                    logs=list(map(json.loads,f))
                frames=game['frames']
                actions=frames[seat+1::2]
                assert 0<=len(actions)-len(logs)<=1
                missing+=len(actions)-len(logs)
                key=hashlib.sha256(('v7-opening-v1/'+side).encode()).digest()
                hits={flag:[] for flag in FLAGS}
                for turn,(action,r) in enumerate(zip(actions,logs),1):
                    i=2*(turn-1)+seat
                    m=action['move']
                    assert r['decision']==turn and r['move']==m
                    if turn<=8:
                        old=frames[i-1]['move'] if i>=2 else '-'
                        key=preparation.base.key(key,old,[f[side] for f in frames[max(0,i-1):i+1]])
                    search=r.get('decisionSource')=='search'
                    white=search and turn<=8 and m in table[side].get(key.hex(),{})
                    black=search and side=='black' and turn==2 and key.hex()==prep['proof']['input']
                    single=turn>=5 and search and r['positions']==1 and not r['approximateBelief'] and r['overflowUpdates']==0
                    depleted=r.get('empty') is True
                    for flag,hit in zip(FLAGS,(white,black,white or black,single,depleted,white or black or single)):
                        if hit:
                            hits[flag].append(turn)
                p=VALUES[game['result']]
                rows.append(dict(game=path.name,seed=block['seed'],side=side,points=p if seat==0 else 1-p,at=hits,
                                 reason=game['reason'],missingLast=len(actions)-len(logs)))
    assert len(rows)==600 and sum(r['points'] for r in rows)==300
    results={k:score(rows,k) for k in FLAGS}
    archive.write(OUT,dict(pins={str(f.relative_to(ROOT)):archive.digest(f) for f in
                       (archive.OUTPUT,preparation.PLAN,tablefile,Path(__file__).resolve())},
          method='Descriptive upper bounds on 300 archived natural-start Linux v7-v7 games at 180+2, counting each player perspective once. Credit an oracle with a full point on every reached seat, retaining the original points elsewhere. The two copies sharing seeds and the two seats in a game are correlated. This arithmetic holds for a policy identical to native v7 until its first enrolled private decision, no overhead effects, and observed trajectories. The Black Gambit definition generously includes all native moves, even its visible capture. A singleton is from own turn five onward and requires search, positions=1, approximateBelief=false, and overflowUpdates=0. Empty refers only to logs explicitly flagging an empty set. Missing final diagnostics are counted and not inferred.',
          games=len(rows)//2,seats=len(rows),matchedSeeds=len({r['seed'] for r in rows}),missingLast=missing,
          terminations=dict(Counter(r['reason'] for r in rows if r['side']=='white')),opportunities=results,rows=rows))
    print(json.dumps({k:{'reached':sum(x['reached'] for x in r['colors'].values()),'headroom':r['headroom'],
                         'ceiling':r['oracleFraction']} for k,r in results.items()}))


if __name__=='__main__':
    run()
