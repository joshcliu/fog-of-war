"""Independent sealed-wire/export and saved-prediction arithmetic audits."""
from collections import defaultdict
import json
from pathlib import Path

from benchmarks.belief_value.data import ROOT, read, sha


def data_review(plan, output):
    inv = read(ROOT/plan['inventory']); expected_games = {g['id']:g for g in inv['games']}
    bytrajectory = defaultdict(list); split_groups = {}; count = 0; seen = set()
    for split in ('train','validation','test'):
        rows = read(output/'data'/(split+'.json')); split_groups[split] = {r['group'] for r in rows}
        for row in rows:
            assert row['id'] not in seen and row['split'] == split; seen.add(row['id'])
            game = expected_games[row['game']]
            assert not game['censored'] and row['split'] == game['split'] and row['group'] == game['group']
            bytrajectory[row['trajectory']].append(row); count += 1
    for split, minimum in zip(('train','validation','test'),(80,24,24)):
        assert len(split_groups[split]) >= minimum
        for other in split_groups:
            if split != other: assert split_groups[split].isdisjoint(split_groups[other])
    total_expected = 0; keys = {}; original_splits = defaultdict(set)
    for identity, game in expected_games.items():
        folder = ROOT/game['folder']; replay = read(folder/'replay.json')
        moves = tuple(f['move'] for f in replay['frames'][1:])
        for key in [('full',moves)]+([('prefix24',moves[:24])] if len(moves)>=24 else []):
            if key in keys: assert keys[key] == game['group']
            keys[key] = game['group']
        original_splits[game['group']].add(game['nominalSplit'])
        kinds = {'white':'v5' if game['white'] else game['opponent'],
                 'black':game['opponent'] if game['white'] else 'v5'}
        if game['censored']:
            assert not any(k.startswith(identity+':') for k in bytrajectory); continue
        for side, kind in kinds.items():
            if kind != 'v5': continue
            records = {r['ply']:r for r in (json.loads(s) for s in (folder/(side+'-belief.jsonl')).read_text().splitlines())}
            metrics = {r['ply']:r for r in (json.loads(s) for s in (folder/(side+'-metrics.jsonl')).read_text().splitlines())}
            rows = bytrajectory[identity+':'+side]; wire = replay['protocol']['events']
            outputs = [(i,e) for i,e in enumerate(wire) if e['side']==side and e['direction']=='output'
                       and e['text'].startswith('move ') and plan['eligiblePlies'][0]<=e['ply']<=plan['eligiblePlies'][1]]
            assert len(rows) == len(outputs); total_expected += len(outputs)
            for row,(index,event) in zip(rows,outputs):
                ply = event['ply']; rec = records[ply]; metric = metrics[ply]
                prefix = [e for e in wire[:index] if e['side']==side]
                obs = [e['text'] for e in prefix if e['direction']=='input' and len(e['text'])==64
                       and set(e['text']) <= set('?-PNBRQKpnbrqk')]
                assert len(obs) == ply+1 and rec['privateInputs'] == obs[-len(rec['privateInputs']):]
                memory = list('?'*64); last = [-1]*64
                for t, view in enumerate(obs):
                    for square, piece in enumerate(view):
                        if piece != '?': memory[square] = piece; last[square] = t
                clock = float(next(e['text'] for e in reversed(prefix) if e['direction']=='input'))
                raw = rec['rawSearch']; other = kinds['black' if side=='white' else 'white']
                expected = dict(side=side, view=obs[-1], memory=''.join(memory),
                    ages=[ply-t if t>=0 else ply+1 for t in last], clock=clock, ply=ply,
                    opponentPolicy=other, searchValue=raw['value'] if raw else None,
                    worldCount=rec['population'], complete=rec['enumerationComplete'],
                    truncated=bool(metric['truncated']), roots=len(rec['searchedBoards']),
                    policy=raw['policy'] if raw else {}, legal=rec['legal'], boards=rec['boards'])
                assert row['features'] == expected
                target = .5 if replay['result']=='1/2-1/2' else float((replay['result']=='1-0')==(side=='white'))
                assert row['label'] == target and row['id']==identity+':'+side+':'+str(ply)
    for game in inv['games']:
        if len(original_splits[game['group']])>1: assert game['split']=='train'
    assert count == total_expected
    return dict(passed=True, rows=count, groups={k:len(v) for k,v in split_groups.items()},
                privateWireReconstructed=True, groupingCheckedWithoutLabels=True, labelsSeparated=True)


def prediction_review(plan, output):
    import numpy as np
    rows = read(output/'data/test.json'); valid = read(output/'data/validation.json')
    pred = read(output/'predictions.json'); report = read(output/'evaluation.json')
    exported=read(output/'data/export.json')
    assert all(sha(output/'data'/name)==digest for name,digest in exported['files'].items())
    assert pred['ids'] == [r['id'] for r in rows]
    groups = sorted({r['group'] for r in rows}); assert groups == pred['groups']
    def errors(data, probs):
        buckets = defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
        assert len(data)==len(probs)
        for r,p in zip(data,probs):
            assert np.isfinite(p) and 0<=p<=1
            buckets[r['group']][r['game']][r['trajectory']].append((float(p)-r['label'])**2)
        return {g:float(np.mean([np.mean([np.mean(ts) for ts in traj.values()]) for traj in games.values()]))
                for g,games in buckets.items()}
    values = {}
    for key, p in pred['predictions'].items():
        values[key] = errors(rows,p)
        for group, score in values[key].items(): assert abs(score-report['groupBrier'][key][group])<1e-12
        fit = read(output/key/'result.json'); vp_path = output/key/'validation-predictions.json'; vp = read(vp_path)
        assert sha(vp_path) == fit['validationPredictionsSha256']
        assert vp['ids'] == [r['id'] for r in valid] and len(vp['predictions']) == plan['epochs']
        assert len(fit['epochs']) == plan['epochs'] and fit['testPredictions'] == 0
        assert fit['openedDataFiles'] == {str((output/'data'/n).relative_to(ROOT)):sha(output/'data'/n)
                                         for n in ('train.json','validation.json')}
        for epoch,pv in zip(fit['epochs'],vp['predictions']):
            score = float(np.mean(list(errors(valid,pv).values())))
            assert abs(score-epoch['validationBrier'])<1e-12
            assert sha(ROOT/epoch['checkpoint'])==epoch['sha256']
        assert fit['selected']==min(fit['epochs'],key=lambda e:(e['validationBrier'],e['epoch']))
        assert pred['checkpoints'][key]==fit['selected']
    assert len(values)==8 and pred['checkpoints']==read(output/'selected-before-test.json')
    indices=np.random.default_rng(plan['bootstrapSeed']).integers(0,len(groups),(10000,len(groups)))
    all_pass=True; assert len(report['comparisons'])==6
    for comparison in report['comparisons']:
        seed = comparison['seed']; jk=f'joint-{seed}'; bk=f"{comparison['comparator']}-{seed}"
        joint=np.array([values[jk][g] for g in groups]); base=np.array([values[bk][g] for g in groups]); gain=base-joint
        relative=float(gain.mean()/base.mean()) if base.mean() else 0.
        interval=np.percentile(gain[indices].mean(axis=1),[2.5,97.5])
        assert abs(relative-comparison['relativeBrierGain'])<1e-12
        assert np.max(np.abs(interval-comparison['paired95Gain']))<1e-12
        subgroup_ok=True
        for sub in comparison['subgroups']:
            def selected(r):
                value = ('early' if r['features']['ply']<40 else 'middle' if r['features']['ply']<80 else 'late')
                return (value if sub['field']=='phase' else r['features'][sub['field']]) == sub['value']
            ix=[i for i,r in enumerate(rows) if selected(r)]; rs=[rows[i] for i in ix]
            delta=float(np.mean(list(errors(rs,[pred['predictions'][jk][i] for i in ix]).values()))-
                        np.mean(list(errors(rs,[pred['predictions'][bk][i] for i in ix]).values())))
            assert abs(delta-sub['brierRegression'])<1e-12 and sub['groups']==len({r['group'] for r in rs})
            subgroup_ok &= delta<=.02
        ok=relative>=.05 and interval[0]>0 and subgroup_ok
        assert bool(ok)==comparison['passed']; all_pass &= ok
    latency_ok=True
    chosen=sorted(rows,key=lambda r:(-len(r['features']['boards']),r['id']))[:32]
    assert len(report['latencies'])==2
    for data in report['latencies'].values():
        assert data['ids']==[r['id'] for r in chosen] and len(data['samplesMilliseconds'])==320
        assert data['worlds']==[len(r['features']['boards']) for r in chosen]
        assert min(data['samplesMilliseconds'])>0 and len(data['cachedBatch32Milliseconds'])==200
        p95=float(np.percentile(data['samplesMilliseconds'],95))
        assert abs(p95-data['p95Milliseconds'])<1e-12; latency_ok &= p95<=50
    assert report['predictionPassed']==bool(all_pass) and report['latencyPassed']==bool(latency_ok)
    assert report['gatesPassed']==bool(all_pass and latency_ok)
    return dict(passed=True, models=8, checkpoints=8*plan['epochs'], testRows=len(rows), testGroups=len(groups),
                predictionGatePassed=bool(all_pass), latencyGatePassed=bool(latency_ok), strengthEvidence=False)
