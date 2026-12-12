"""Audit closed 4M/16M games and compare time usage on shared openings."""
import gzip
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median, mean
import random

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/sketch5-v7-cap16-search2-2026-11-23-v1'


def unpack(path):
    with gzip.open(path,'rt') as stream:return [json.loads(row) for row in stream]


def audit(out):
    results=json.loads((out/'result.json').read_bytes())
    package=json.loads((out/'package.json').read_bytes())
    assert sha256((out/package['file']).read_bytes()).hexdigest()==package['sha256']
    if 'duel' not in results.get('stages',{}):return dict(status='no complete duel in this execution')
    cells=defaultdict(list)
    blocks=defaultdict(dict)
    for spec in json.loads((out/'duel-roster.json').read_bytes()):
        folder=out/'duel'/spec['id']
        r=json.loads((folder/'audited.json').read_bytes())
        assert all(r[k]==v for k,v in spec.items())
        with gzip.open(folder/'replay.json.gz','rt') as f:g=json.load(f)
        side=spec['color'];seat=0 if side=='white' else 1
        actual=g['frames'][1+seat::2]
        assert g.get('failedSide')==r['forfeit']
        assert int(g['result']=='1-0')+(g['result']=='1/2-1/2')*.5==(r['points'] if seat==0 else 1-r['points'])
        tracefile=folder/(side+'.jsonl.gz')
        trace=unpack(tracefile) if tracefile.exists() else []
        assert tracefile.exists() or r['forfeit']
        assert all(t['move']==f['move'] for t,f in zip(trace,actual))
        moves=trace[len(spec['opening'])//2:len(actual)]
        clocks=[t['bank'] for t in moves]
        data=dict(id=r['id'],points=r['points'],endClock=g['frames'][-1]['clocks'][seat],minimumBank=min(clocks,default=0),
                  beliefSeconds=sum(t.get('beliefSeconds',0) for t in moves),
                  clockSeconds=sum(t['replySeconds'] for t in moves),turns=len(moves),
                  searchTurns=sum(t['decisionSource']=='search' for t in moves),
                  searchIterations=[t['iterations'] for t in moves if t['decisionSource']=='search' and 'iterations' in t],
                  fallbackTurns=sum(t['decisionSource']!='search' for t in moves),extended=r['extended'],
                  above4=r['above4'],pressure=r['pressure'],peakBoards=r['largestCommitted'],
                  rssMiB=r['rss'].get(side,0)/2**20,forfeit=r['forfeit'],reason=r['reason'])
        cells[spec['arm']].append(data)
        blocks[spec['seed'],side][spec['arm']]=data
    assert len(blocks)==50 and all(len(a)==4 for a in blocks.values())
    byArm={}
    for arm,rows in cells.items():
        check=results['stages']['duel']['scores']['v7-'+arm]
        assert sum(r['points'] for r in rows)==check['points'] and len(rows)==50
        iters=[i for r in rows for i in r['searchIterations']]
        byArm[arm]=dict(points=check['points'],scoreInterval=check['ci95'],highestMiB=max(r['rssMiB'] for r in rows),
                 medianEndClock=median(r['endClock'] for r in rows),medianBeliefSecondsPerGame=median(r['beliefSeconds'] for r in rows),
                 medianIterations=median(iters) if iters else None,replySecondsPerMove=sum(r['clockSeconds'] for r in rows)/sum(r['turns'] for r in rows),
                 fallbackTurns=sum(r['fallbackTurns'] for r in rows),totalTurns=sum(r['turns'] for r in rows),
                 above4Turns=sum(r['above4'] for r in rows),gamesOver4=sum(r['above4']>0 for r in rows),
                 pressureGames=sum(bool(r['pressure']) for r in rows),widerSecondsTurns=sum(r['extended'] for r in rows),
                 peakCommitted=max(r['peakBoards'] for r in rows),forfeits=[r['id'] for r in rows if r['forfeit']])
    signs=Counter()
    examples={}
    for group in blocks.values():
        combined,fast=group['wideLong16'],group['fast4']
        sign='gained' if combined['points']>fast['points'] else 'lost' if combined['points']<fast['points'] else 'equal'
        signs[sign]+=1
        if sign!='equal' and combined['above4'] and sign not in examples:
            examples[sign]={k:{n:r[n] for n in ('id','points','endClock','beliefSeconds','peakBoards','reason')} for k,r in group.items()}
    # Resample whole two-color openings jointly across all four configurations.
    by_seed=defaultdict(list)
    for (seed,side),arms in blocks.items():
        f,w,t,b=(arms[k]['points'] for k in ('fast4','wide16','long4','wideLong16'))
        by_seed[seed].append(((w-f+b-t)/2,(t-f+b-w)/2,b-w-t+f))
    effects={}
    for i,name in enumerate(('capacity','refinement','interaction')):
        values=[mean(r[i] for r in both) for _,both in sorted(by_seed.items())]
        rng=random.Random(3470000101)
        resamples=sorted(mean(rng.choices(values,k=len(values))) for _ in range(10000))
        effects[name]=dict(delta=mean(values),ci95=[resamples[249],resamples[9749]])
    return dict(games=sum(len(v) for v in cells.values()),factorialEffects=effects,byArm=byArm,
                sameOpeningAndSeat=signs,illustrations=examples,contrasts=results['stages']['duel']['pairedContrasts'])



def inspect_large_beliefs(out):
    rows=[]
    for spec in json.loads((out/'duel-roster.json').read_bytes()):
        if spec['arm'] not in ('wide16','wideLong16'):continue
        trace=out/'duel'/spec['id']/(spec['color']+'.jsonl.gz')
        for turn in unpack(trace):
            if turn['decisionSource']=='prefix' or turn.get('positions',0)<=4000000:continue
            keys=('seq','positions','carriedWorlds','freshWorlds','rootWorlds','sampleCandidates','tacticalSwaps','decisionSource','move')
            rows.append(dict(game=spec['id'],**{k:turn.get(k) for k in keys}))
    return dict(decisions=len(rows),games=len({r['game'] for r in rows}),search=sum(r['decisionSource']=='search' for r in rows),
                freshDraws=sum((r['freshWorlds'] or 0)>0 for r in rows),evidence=rows)


if __name__=='__main__':
    out=ROOT/'results/local-cap16-search2-audit-2026-11-23-v1.json'
    data=json.dumps(audit(OUT),indent=2)+'\n'
    if out.exists():assert out.read_text()==data
    else:out.write_text(data)
    if 'duel' in json.loads((OUT/'result.json').read_bytes()).get('stages',{}):
        evidence=ROOT/'results/local-cap16-large-belief-search-2026-11-23.json'
        body=json.dumps(inspect_large_beliefs(OUT),indent=2)+'\n'
        if evidence.exists():assert body==evidence.read_text()
        else:evidence.write_text(body)
