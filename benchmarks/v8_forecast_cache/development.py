"""Mac-only crossover on a separate archive. The Linux decision panel stays prospective."""
from contextlib import closing
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace
import json
import os
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve import player
from benchmarks.v8_forecast_cache import qualify as q, contracts

OUT=ROOT/'results/local-v8-forecast-cache-crossover-2026-11-22-v1'
ARCHIVE=ROOT/'results/sketch5-v7-sighting-response-2026-11-22-v1'
PLAN=ROOT/'benchmarks/plans/sketch5-v8-forecast-cache-2026-11-22-v1.json'
WORK_KEYS=('choice','strategy','rootWorlds','positions','iterations','expansions','stockfishCalls')


def probe(p, table, game, side, origin, seed, arm):
    color=('white','black')[side]
    settings=SimpleNamespace(brain=str(OUT/'brain'),seed=seed,rounds=24,
                             engine=str(ROOT/'reference/assets/stockfish14'))
    frames=game['frames']
    stream=[]; future=[]; preparation={}
    with closing(player.Worker(settings,'candidate',color[0])) as worker:
        for turn in range(1,origin+3):
            ply=2*(turn-1)+side
            actual='-' if turn==1 else frames[ply-1]['move']
            if actual!='-':stream.append(actual)
            views=[f[color] for f in frames[max(0,ply-1):ply+1]]
            stream.extend(views)
            if turn>origin:q.lab(worker,'CACHEMEASURE '+str(arm))
            deadline=time.monotonic()+45
            worker.send(player.wire(turn,actual,'-',180.,deadline,views))
            row=worker.read(deadline)
            if not row or row['choice']=='-':raise RuntimeError('incomplete development decision')
            if turn==origin and arm>=0:
                start=time.monotonic()
                sealed=frames[ply+1]['move']
                paths=q.predictions.offer(table,color,stream,turn,sealed)
                if arm<2:paths=[x for x in paths if x[3]=='-']
                cmd=q.plan_command(arm,sealed,paths,max(0,.475-(time.monotonic()-start)))
                preparation=q.lab(worker,cmd)
                preparation['charged']=time.monotonic()-start
                if preparation['charged']>.5:raise RuntimeError('development budget exceeded')
            if turn>origin:
                assert row['iterations']==34
                future.append(dict(work={k:row[k] for k in WORK_KEYS},hits=row['menuHits'],
                    rootHits=row['constructionHits'],build=row['constructionSeconds'],search=row['searchSeconds']))
    return dict(arm=arm,preparation=preparation,future=future)


def main():
    p=q.read(PLAN)
    with compute_slot(OUT.name):
        OUT.mkdir(exist_ok=False)
        sources=ROOT/p['parentStudy']/'native/sources'
        q.save(OUT/'build.json',q.build.build(OUT,sources))
        contracts.main(p,OUT,True)
        table=q.read(ROOT/p['forecast'])['rows']
        available=sorted(q.predictions.archive.linux_games(ARCHIVE,'off'),key=lambda t:t[0]['id'])
        cases=[]
        for opponent in q.old.RIVALS:
            for side,color in enumerate(('white','black')):
                pool=[x for x in available if x[0]['opponent']==opponent and x[0]['color']==color]
                for (spec,game,digest),origin in zip(pool[:2],(2,4),strict=True):
                    cases.append((spec,game,digest,side,origin))
        q.save(OUT/'roster.json',[dict(id=s['id'],sourceDigest=h,side=c,turn=t) for s,g,h,c,t in cases])
        rows=[]
        for i,(spec,game,digest,side,origin) in enumerate(cases):
            order=list(range(-1,4))*2
            rng=random.Random(2767391001+i);rng.shuffle(order)
            probes=[]
            if len(game['frames'])>2*(origin+1)+side:
                for arm in order:
                    row=probe(p,table,game,side,origin,2767351001+i,arm)
                    if probes:
                        assert [x['work'] for x in row['future']]==[x['work'] for x in probes[0]['future']]
                    probes.append(row)
            result=dict(id=spec['id'],opponent=spec['opponent'],side=side,turn=origin,arms=probes)
            q.save(OUT/(spec['id']+'.json'),result);rows.append(result)
        stats={}
        for arm in range(4):
            gains=[];hits=[];root_hits=[];charges=[]
            for row in rows:
                samples=row['arms']
                if not samples:
                    gains.append(0.);hits.append(0);root_hits.append(0);charges.append(0.);continue
                warm=[x for x in samples if x['arm']==arm]; cold=[x for x in samples if x['arm']==-1]
                gains.append(sum(median(x['future'][h]['build'] for x in cold)-
                                 median(x['future'][h]['build'] for x in warm) for h in range(2)))
                hits.append(sum(x['hits'] for x in warm[0]['future']))
                root_hits.append(sum(x['rootHits'] for x in warm[0]['future']))
                charges.append(median(x['preparation']['charged'] for x in warm))
            stats[arm]=dict(meanConstructionSaving=mean(gains),totalHits=sum(hits),constructionHits=sum(root_hits),
                            parentsWithHits=sum(n>0 for n in hits),meanCharged=mean(charges))
        summary=dict(parents=len(rows),terminalBeforePanel=sum(not x['arms'] for x in rows),arms=stats,
                     platform='Mac; archived own moves and private observations; isolated 24-pass decisions')
        q.save(OUT/'result.json',summary);print(json.dumps(summary))


if __name__=='__main__':main()
