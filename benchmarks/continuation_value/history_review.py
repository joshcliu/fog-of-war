"""Independent protocol/label and saved-prediction audit; no fitting imports."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def data_review(plan,out):
    inventory=read(ROOT/plan['inventory']);games={g['id']:g for g in inventory['games']}
    split_groups={};count=0;seen=set();rows_by_game=defaultdict(list)
    for split in ('train','validation','test'):
        rows=read(out/'data'/f'{split}.json');split_groups[split]={r['group'] for r in rows}
        for r in rows:
            assert r['id'] not in seen;seen.add(r['id']);assert r['split']==split
            rows_by_game[r['game']].append(r);count+=1
    for a in split_groups:
        for b in split_groups:
            if a!=b:assert split_groups[a].isdisjoint(split_groups[b])
    assert len(split_groups['train'])>=20 and len(split_groups['validation'])>=6 and len(split_groups['test'])>=10
    total_expected=0
    for identity,g in games.items():
        replay=read(ROOT/g['files']['replay.json']);events=replay['protocol']['events']
        metrics={r['ply']:r for r in (json.loads(s) for s in (ROOT/g['files']['candidate-metrics.jsonl']).read_text().splitlines()) if 'move' in r}
        output_events=[(i,e) for i,e in enumerate(events) if e['side']==g['side'] and e['direction']=='output'
                       and e['text'].startswith('move ') and 24<=e['ply']<=120]
        assert len(rows_by_game[identity])==len(output_events);total_expected+=len(output_events)
        for r,(index,event) in zip(rows_by_game[identity],output_events):
            prefix=[e for e in events[:index] if e['side']==g['side']]
            obs=[e['text'] for e in prefix if e['direction']=='input' and len(e['text'])==64 and set(e['text'])<=set('?-PNBRQKpnbrqk')]
            own=[e['text'].split()[1] for e in prefix if e['direction']=='output' and e['text'].startswith('move ')]
            clock=float(next(e['text'] for e in reversed(prefix) if e['direction']=='input'))
            m=metrics[event['ply']]
            expected=dict(side=g['side'],observations=obs,ownMoves=own,action=event['text'][5:],clock=clock,
                ply=event['ply'],ownPolicy=g['ownPolicy'],opponentPolicy=g['opponentPolicy'],
                searchValue=m.get('search',{}).get('value'),currentWorlds=m['currentWorlds'])
            assert r['features']==expected and r['eventIndex']==index and r['group']==g['group'] and r['split']==g['split']
            assert r['label']==(.5 if replay['result']=='1/2-1/2' else float((replay['result']=='1-0')==(g['side']=='white')))
            assert len(obs)==event['ply']+1 and len(own)==event['ply']//2
            assert obs[-len(m['privateInputs']):]==m['privateInputs']
    assert total_expected==count
    return dict(passed=True,rows=count,games=len(rows_by_game),groups={k:len(v) for k,v in split_groups.items()},
                completePrivatePrefixes=True,labelsSeparated=True,futureAndOtherRoleExcluded=True)


def prediction_review(plan,out):
    import numpy as np
    data=read(out/'data/test.json');pred=read(out/'predictions.json');report=read(out/'evaluation.json')
    assert pred['ids']==[r['id'] for r in data]
    groups=sorted({r['group'] for r in data});assert pred['groups']==groups
    values={}
    def aggregate(rows,prob):
        buckets=defaultdict(lambda:defaultdict(list))
        for r,p in zip(rows,prob):buckets[r['group']][r['game']].append((float(p)-r['label'])**2)
        return {g:sum(sum(a)/len(a) for a in bygame.values())/len(bygame) for g,bygame in buckets.items()}
    for key,p in pred['predictions'].items():
        assert len(p)==len(data) and all(np.isfinite(v) and 0<v<1 for v in p)
        values[key]=aggregate(data,p)
        assert all(abs(v-report['groupBrier'][key][g])<1e-12 for g,v in values[key].items())
        fit=read(out/key/'result.json');assert len(fit['epochs'])==plan['epochs']
        assert fit['selected']==min(fit['epochs'],key=lambda x:(x['validationBrier'],x['epoch']))
        assert pred['checkpoints'][key]==fit['selected'] and sha(fit['selected']['checkpoint'])==fit['selected']['sha256']
        assert fit['openedDataFiles']=={str(out/'data'/n):sha(out/'data'/n) for n in ('train.json','validation.json')}
        for epoch in fit['epochs']:assert sha(epoch['checkpoint'])==epoch['sha256']
    draws=np.random.default_rng(plan['bootstrapSeed']).integers(0,len(groups),(10000,len(groups)))
    passed=True
    for row in report['comparisons']:
        seed=row['seed'];base=row['comparator'];h=np.array([values[f'history-{seed}'][g] for g in groups]);b=np.array([values[f'{base}-{seed}'][g] for g in groups])
        gain=float((b-h).mean()/b.mean());lower=float(np.percentile((b-h)[draws].mean(1),2.5))
        assert abs(gain-row['relativeBrierGain'])<1e-12 and abs(lower-row['paired95LowerGain'])<1e-12
        subgroup_ok=True
        for sub in row['subgroups']:
            ix=[i for i,r in enumerate(data) if r['features'][sub['field']]==sub['value']]
            rs=[data[i] for i in ix]
            hs=aggregate(rs,[pred['predictions'][f'history-{seed}'][i] for i in ix])
            bs=aggregate(rs,[pred['predictions'][f'{base}-{seed}'][i] for i in ix])
            delta=sum(hs.values())/len(hs)-sum(bs.values())/len(bs)
            assert abs(delta-sub['brierRegression'])<1e-12;subgroup_ok &= delta<=.02
        ok=gain>=.05 and lower>0 and subgroup_ok;assert row['passed']==ok;passed &=ok
    latency=True
    for v in report['latencies'].values():
        assert v['batch']==32 and len(v['samples'])==200 and min(v['samples'])>0
        p95=float(np.percentile(v['samples'],95));assert abs(p95-v['p95Milliseconds'])<1e-12;latency &=p95<=20
    assert report['predictionPassed']==passed and report['latencyPassed']==latency
    assert report['gatesPassed']==bool(passed and latency)
    return dict(passed=True,models=len(values),testGroups=len(groups),testRows=len(data),
        predictionGatePassed=bool(passed),latencyGatePassed=bool(latency),
        checkpointsChecked=len(values)*plan['epochs'],strengthEvidence=False)
