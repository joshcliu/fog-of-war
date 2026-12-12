"""Forecast the next v7 move before the opponent is asked to play it."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
import math
from pathlib import Path
import random
from statistics import mean, median
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_live_reply_forecasts import build as builder
from benchmarks.v8_reply_depth_factorial import study as field

batch,forks,live,shared=field.batch,field.forks,field.live,field.shared
MODELS=('full','native','uniform','private','blend','smooth')


def combine(a,b):
    return {m:.5*(a.get(m,0.)+b.get(m,0.)) for m in a.keys()|b.keys()}


def predictions(raw):
    native=raw['native']
    flat=raw['uniform']
    alternate=raw['privateProbe'].get('archivedReplies')
    active=alternate is not None
    if active:
        alternate=dict(alternate,END=flat.get('END',0.))
    else:
        alternate=native
    dists=dict(full=raw['full'],native=native,uniform=flat,private=alternate,
               blend=combine(native,alternate),smooth=combine(native,flat) if active else native)
    for name,d in dists.items():
        assert all(math.isfinite(v) and v>=0 for v in d.values()),name
        assert abs(sum(d.values())-1.)<1e-7,(name,sum(d.values()))
    return dists


def metrics(dist,reply):
    prob=dist.get(reply,0.)
    peak=max(dist.values())
    tied=[m for m,w in dist.items() if w>=peak-1e-12]
    return dict(brier=1.+sum(w*w for w in dist.values())-2.*prob,
                probability=prob,top1=(1./len(tied) if reply in tied else 0.))


def get_forecast(seat,move,seed):
    start=time.monotonic()
    raw=field.read_finished(seat.workers[0],f'LABFORECAST {move} {seed}')
    return raw,time.monotonic()-start


def play(p,spec,dest,scope,fixed=False):
    side=spec['side']
    seats=field.seats_for(p | {'baseLaboratory':p['frozenExperiment']},spec,scope,rounds=4 if fixed else 0)
    game=live.Game()
    record=dict(index=spec['index'],side=side,prescribed=bool(spec['opening']),turn=spec['turn'])
    def finish(reason,outcome=None):
        live.log_game(dest,'prefix',game,outcome or dict(result='*',reason=reason))
        return record | dict(reason=reason,outcome=outcome)
    for ply in range(2*(spec['turn']-1)+side):
        end=live.end(game)
        if end:return finish('game ended before landmark',end)
        forced=spec['opening'][ply] if ply<len(spec['opening']) else None
        early=field.prefix_move(game,seats,forced)
        if early:return finish('game ended before landmark',early)
    end=live.end(game)
    if end:return finish('game ended before landmark',end)
    row,early=live.decide(game,seats)
    if early:return finish('focal decision failed',early)
    assert row['decision']==spec['turn'] and game.seat==side
    if row['decisionSource']!='search' or seats[side].context is None:
        return finish('ordinary search unavailable')
    move=row['move']
    evidence,seconds=get_forecast(seats[side],move,spec['seed']+77)
    record.update(move=move,bank=row['bank'],seconds=seconds,paths=evidence['paths'])
    if not evidence['paths']:return finish('zero current policy mass')
    dists=predictions(evidence)
    if fixed:
        again,_=get_forecast(seats[side],move,spec['seed']+77)
        assert evidence==again
    # Write once, before the opponent receives its next observation.
    shared.save(dest/'forecast.json',dict(predictedAfter=move,raw=evidence,models=dists))
    end=live.commit(game,row) or live.end(game)
    if end:
        reply='END'
        record['replySource']='terminal'
    else:
        answer,early=live.decide(game,seats)
        if early:return finish('opponent decision failed',early)
        reply=answer['move']
        record['replySource']=answer['decisionSource']
        end=live.commit(game,answer) or live.end(game)
    assert reply=='END' or game.frames[-1]['move']==reply
    record.update(reply=reply,active='archivedReplies' in evidence['privateProbe'],
        nativeMass=evidence['searchedMass'],directMass=evidence['expandedMass'],
        legalPanel=evidence['legalPanel'].get(reply,0.),legalFull=evidence['legalFull'].get(reply,0.),
        scores={name:metrics(d,reply) for name,d in dists.items()})
    return finish('graded',end)


def qualify(p,dest):
    case=field.base.parent.example(p)
    def replay(folder):
        with ExitStack() as stack:
            return forks.replay_private_prefix(p,case,ROOT/folder/'brain',4,stack)[2]
    assert replay(p['output'])==replay(p['frozenExperiment'])
    reports=[]
    for side,color in enumerate(('white','black')):
        with gzip.open(ROOT/p['privateFixtures'][color],'rt') as f:frames=json.load(f)['frames']
        folder=dest/color
        folder.mkdir()
        with ExitStack() as stack:
            report=play(p,dict(index=side,side=side,turn=(len(frames)-1)//2+1,
                seed=p['qualificationSeed']+side,opening=[f['move'] for f in frames[1:]]),folder,stack,True)
        assert report['reason']=='graded' and report['paths']>0
        reports.append(report)
    assert any(r['active'] for r in reports)
    return dict(fixedParity=True,repeatable=True,checked=reports)


def bootstrap_gain(rows,baseline,seed):
    strata=[[] for _ in range(2)]
    for r in rows:
        delta=0.
        if r['reason']=='graded':
            delta=r['scores'][baseline]['brier']-r['scores']['blend']['brier']
        strata[int(r['prescribed'])].append(delta)
    rng=random.Random(seed)
    samples=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(rows) for _ in range(10000))
    return dict(mean=sum(map(sum,strata))/len(rows),paired95=[samples[249],samples[9749]])


def summarize(rows,p):
    assert sorted(r['index'] for r in rows)==list(range(len(p['origins'])))
    out=ROOT/p['output']
    for path,h in forks.read(out/'build.json').items():assert shared.sha(out/path)==h
    result={}
    for side,color in enumerate(('white','black')):
        games=[r for r in rows if r['side']==side]
        data=[r for r in games if r['reason']=='graded']
        # Re-read each forecast from disk and reconcile it with the referee and ledger.
        for r in data:
            d=out/'forks'/str(r['index'])
            f=forks.read(d/'forecast.json')
            with gzip.open(d/'prefix.json.gz','rt') as fp:last=json.load(fp)['frames']
            ply=2*(r['turn']-1)+side
            assert last[ply+1]['move']==f['predictedAfter']==r['move']
            assert (last[ply+2]['move'] if len(last)>ply+2 else 'END')==r['reply']
            assert all(abs(metrics(f['models'][m],r['reply'])[k]-r['scores'][m][k])<1e-8
                       for m in MODELS for k in ('brier','probability','top1'))
        result[color]=dict(scheduled=len(games),graded=len(data),status=Counter(r['reason'] for r in games),
            replySources=Counter(r['replySource'] for r in data),active=sum(r['active'] for r in data),terminalLabels=sum(r['reply']=='END' for r in data),
            forfeits=[r['index'] for r in games if (r['outcome'] or {}).get('failedSide')],
            outsideFullMenu=sum(r['legalFull']==0 for r in data),outsidePanelMenu=sum(r['legalPanel']==0 for r in data),
            meanPolicyCoverage=mean(r['nativeMass'] for r in data) if data else None,
            medianForecastSeconds=median(r['seconds'] for r in data) if data else None,
            models={m:{k:mean(r['scores'][m][k] for r in data) if data else None
                       for k in ('brier','probability','top1')} for m in MODELS},
            gainPerScheduled={m:bootstrap_gain(games,m,p['bootstrapSeed']+side)
                              for m in ('full','native','smooth')})
    b=result['black']
    gains=b['gainPerScheduled']
    result['qualifiesForBlackDecisionStudy']=(b['graded']>=80 and b['active']>=32 and
        gains['native']['mean']>=.015 and gains['native']['paired95'][0]>0 and
        gains['smooth']['paired95'][0]>0 and gains['full']['mean']>=0 and
        not any(result[k]['forfeits'] for k in ('white','black')))
    return result


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan['output']
    if len(sys.argv)==2:
        with (forks.compute_slot(plan['id']),patch.object(batch,'__file__',__file__),
              patch.object(batch.method,'build',builder.build),patch.object(batch,'summarize',summarize),
              patch.object(shared.bounded,'run_logged',field.lanes.run_logged)):
            batch.run(plan,path,out)
    else:
        field.base.parent.configure(plan)
        stage=sys.argv[2];index=int(sys.argv[3]);dest=out/stage/str(index)
        with ExitStack() as stack:
            result=qualify(plan,dest) if stage=='qualification' else play(plan,plan['origins'][index],dest,stack)
        shared.save(dest/'receipt.json',result)
