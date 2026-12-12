"""Compare timed v7 replies across archived runs with the same two engine seeds."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import statistics

from benchmarks.v7_target_structure.private_reply_index import NAMES, ROOT, SIDES, digest, write


OUTPUT = ROOT/'results/local-v7-same-seed-private-history-reproducibility-2026-11-27.json'


def read_arm(folder):
    with gzip.open(folder/'replay.json.gz','rt') as f:
        game = json.load(f)
    assert game['white']==game['black']=='v7' and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
    turns = {}
    for side,seat in enumerate(SIDES):
        with gzip.open(folder/(seat+'.jsonl.gz'),'rt') as f:
            turns[side] = [json.loads(line) for line in f]
        accepted = game['frames'][side+1::2]
        # The supervisor writes the final metrics after printing the move.
        assert len(accepted)-len(turns[side]) in (0,1)
        for i,(log,frame) in enumerate(zip(turns[side],accepted)):
            assert log['decision']==i+1 and log['move']==frame['move']
        if len(turns[side])<len(accepted):
            turns[side].append({})
    return game,turns


def summarize(rows):
    pure = [r for r in rows if r['bothPure']]
    post = [r for r in rows if r['worldsDiverged']]
    banks=[r['bankDifference'] for r in rows if r['bankDifference'] is not None]
    return dict(decisions=len(rows),same=sum(r['same'] for r in rows),bothPure=len(pure),
                pureDisagreements=sum(not r['same'] for r in pure),
                afterHiddenDivergence=len(post),sameAfterHiddenDivergence=sum(r['same'] for r in post),
                medianAbsBankDifference=statistics.median(banks) if banks else None)


def run():
    release = digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    rows,blocks,pins = [],[],{}
    for name in NAMES:
        folder=ROOT/'results'/name
        assert json.loads((folder/'protocol.json').read_bytes())['release']==release
        grouped=defaultdict(dict)
        for path in sorted((folder/'direct').glob('direct-v7-*-v7-*/spec.json')):
            spec=json.loads(path.read_bytes())
            assert spec['arm']==spec['opponent']=='v7'
            grouped[spec['seed']][spec['color']] = (spec,path.parent)
        for seed,arms in sorted(grouped.items()):
            assert set(arms)==set(SIDES)
            (spec,a),(other,b)=(arms[s] for s in SIDES)
            for k in ('opening','whiteSeed','blackSeed'):
                assert spec[k]==other[k]
            for f in (a,b):
                for n in ('replay.json.gz','white.jsonl.gz','black.jsonl.gz','spec.json'):
                    pins[str((f/n).relative_to(ROOT))]=digest(f/n)
            ga,la=read_arm(a)
            gb,lb=read_arm(b)
            fa,fb=ga['frames'],gb['frames']
            live=[True,True]
            diverged=False
            first=None
            prefix=len(spec['opening'])
            for ply in range(min(len(fa),len(fb))-1):
                side=ply%2
                for s,seat in enumerate(SIDES):
                    live[s] &= fa[ply][seat]==fb[ply][seat]
                movea,moveb=fa[ply+1]['move'],fb[ply+1]['move']
                if ply<prefix:
                    assert movea==moveb==spec['opening'][ply]
                elif live[side]:
                    x,y=la[side][ply//2],lb[side][ply//2]
                    pure=all(log.get('decisionSource')=='search' and len(log.get('strategy',{}))==1
                             and math.isclose(log['strategy'].get(log['move'],0.),1.,abs_tol=1e-7)
                             for log in (x,y))
                    rows.append(dict(seed=seed,ply=ply,seat=SIDES[side],mode='prescribed' if prefix else 'natural',
                                     same=movea==moveb,actions=[movea,moveb],bothPure=pure,
                                     iterations=[x.get('iterations'),y.get('iterations')],
                                     bankDifference=abs(x['bank']-y['bank']) if x and y else None,worldsDiverged=diverged))
                if movea!=moveb:
                    if first is None:
                        first=ply+1
                    live[side]=False
                    diverged=True
                if not any(live):
                    break
            blocks.append(dict(source=name,seed=seed,prefix=prefix,firstDivergence=first,
                               results=[ga['result'],gb['result']],reasons=[ga['reason'],gb['reason']],
                               missingFinalDiagnostics=sum(not team[-1] for arm in (la,lb) for team in arm.values() if team)))
    assert len({r['seed'] for r in blocks})==len(blocks)==300
    strata={}
    for mode in ('natural','prescribed'):
        group=[r for r in rows if r['mode']==mode]
        byturn={}
        for turn in range(1,9):
            part=[r for r in group if r['ply']//2+1==turn]
            byturn[turn]={side:summarize([r for r in part if r['seat']==side]) for side in SIDES}
        bg=[b for b in blocks if bool(b['prefix'])==(mode=='prescribed')]
        times=[b['firstDivergence']-b['prefix'] for b in bg if b['firstDivergence'] is not None]
        strata[mode]=dict(**summarize(group),games=len(bg),everDiverged=len(times),
                          medianFirstDifferentFreePly=statistics.median(times) if times else None,
                          sameResult=sum(b['results'][0]==b['results'][1] for b in bg),byTurn=byturn)
    write(OUTPUT,dict(release=release,pins=pins,summary=strata,blocks=blocks,decisions=rows))


if __name__=='__main__':
    run()
