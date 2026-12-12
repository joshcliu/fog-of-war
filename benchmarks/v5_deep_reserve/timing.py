"""Retrospective clock census of a single submitted-width line per origin."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]
ORIGINS=ROOT/'results/sketch5-obscuro-overflow-fork-2026-11-19-v2/origins'


def quantiles(x):
    if not x:return {}
    x=sorted(x)
    return {'count':len(x),'median':statistics.median(x),'p90':x[int(.9*(len(x)-1))],'p99':x[int(.99*(len(x)-1))],'max':x[-1]}


def inspect(fresh=None):
    moves=[];flags=[];terminal=Counter();games=0; examples=[]
    for f in sorted(ORIGINS.glob('*/score.json')):
        row=json.loads(f.read_text())
        name='prefix'
        if row['triggered']:
            i=row['checkpoint']['widthByBranch'].index(262144);name=f'branch-{i}'
        with gzip.open(f.parent/(name+'.json.gz'),'rt') as h:g=json.load(h)
        games+=1;outcome=g['outcome'];terminal[outcome['reason']]+=1
        last=[1,1]; origin=int(f.parent.name)
        for i,t in enumerate(g['trace']):
            j=int(t['side']=='black')
            assert t['overflowSampleLimit']==262144
            before=g['frames'][i]['clocks'][j]
            elapsed=before+2-g['frames'][i+1]['clocks'][j]
            examples.append((origin,last[j].bit_length(),before,elapsed,False))
            last[j]=int(t['positions'])
            moves.append(dict(elapsed=elapsed,bank=before,belief=t['beliefSeconds'],
                              construction=t['constructionSeconds'],search=t['searchSeconds']-t['constructionSeconds']))
        if outcome['reason']=='Time forfeit':
            j=int(outcome['failedSide']=='black')
            examples.append((origin,last[j].bit_length(),g['frames'][-1]['clocks'][j],None,True))
            flags.append(dict(seed=f.parent.name,bank=g['frames'][-1]['clocks'][j],ply=len(g['trace'])))
    slow=[t for t in moves if t['elapsed']>=10]
    # Descriptive out-of-origin check. Features exist before the new move.
    # Train only on completed decisions in other games. Timeouts are censored.
    warnings=defaultdict(Counter)
    for origin in sorted({r[0] for r in examples}):
        times=defaultdict(list)
        for other,width,bank,cost,flagged in examples:
            if other!=origin and cost is not None:times[width].append(cost)
        for v in times.values():v.sort()
        for other,width,bank,cost,flagged in examples:
            if other!=origin:continue
            samples=times[width]
            prediction=samples[int(.95*(len(samples)-1))] if samples else 0
            for name,warn in [('bankBelow10',bank<10),('previousBeliefSizeP95Plus2',prediction+2>=bank)]:
                if warn:warnings[name]['flagged' if flagged else 'completed']+=1
    fresh_checks={}
    if fresh:
        # Apply the same table trained on the 96 origins to distinct seeds.
        table=defaultdict(list)
        for _,width,_,cost,_ in examples:
            if cost is not None:table[width].append(cost)
        model={k:sorted(v)[int(.95*(len(v)-1))] for k,v in table.items()}
        counts=Counter();events=[]
        for f in sorted(Path(fresh).glob('match/*/score.json')):
            spec=json.loads(f.read_text())
            with gzip.open(f.parent/'replay.json.gz','rt') as h:g=json.load(h)
            for j,side in enumerate(('white','black')):
                with gzip.open(f.parent/(side+'.jsonl.gz'),'rt') as h:rows=[json.loads(l) for l in h]
                played=len(g['frames'][1+j::2]);timed=g.get('failedSide')==side and g['reason']=='Time forfeit'
                for turn in range(played+int(timed)):
                    bank=g['frames'][turn*2+j]['clocks'][j]
                    width=(int(rows[turn-1]['positions']) if turn else 1).bit_length()
                    flagged=turn==played;warn=model.get(width,0)+2>=bank
                    counts['timedOut' if flagged else 'completed']+=1
                    if warn:counts['flaggedWarned' if flagged else 'completedWarned']+=1
                    if flagged:events.append(dict(game=f.parent.name,side=side,bank=bank,warn=warn))
        fresh_checks=dict(counts=counts,flags=events)
    return dict(games=games,fresh24=fresh_checks,outOfOriginClockWarnings=warnings,terminal=terminal,turns=len(moves),turnSeconds=quantiles(t['elapsed'] for t in moves),
                slowTurns=len(slow),slowLargestPhase=Counter(max(('belief','construction','search'),key=t.get) for t in slow),
                slowMedianPhases={k:quantiles(t[k] for t in slow) for k in ('belief','construction','search')},
                flags=flags,flagStartBank=quantiles(t['bank'] for t in flags),
                lowBankTurns=sum(t['bank']<5 for t in moves))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--fresh',type=Path)
    print(json.dumps(inspect(parser.parse_args().fresh),indent=2))
