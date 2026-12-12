"""Independent, engine-free accounting and witness verification of closed results.

Does not import the experiment's optimizer or run any bot/search. Reads every
registered process, game and captured endpoint; excludes no outcome.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def close(x, y):
    assert math.isfinite(x) and math.isfinite(y) and abs(x-y) < 1e-8, (x,y)


def distribution(v, n):
    assert len(v) == n and all(math.isfinite(x) and x >= 0 for x in v)
    close(sum(v), 1.)


def witness(snapshot, result):
    rows = snapshot['ourActionValues']; gifts = snapshot['opponentAlternateValues']
    n, m = len(rows), len(snapshot['actions'])
    assert n > 0 and m > 0 and len(gifts) == n
    assert len(snapshot['rootIds']) == len(set(snapshot['rootIds'])) == n
    assert all(len(row) == m and all(math.isfinite(x) for x in row) for row in rows)
    a = [[x+g for x in row] for row,g in zip(rows,gifts)]
    p, alpha = snapshot['policy'], snapshot['alpha']
    distribution(p,m); distribution(alpha,n)
    for row,v in zip(rows,snapshot['ourWorldValues'],strict=True):
        close(sum(x*q for x,q in zip(row,p)),v)
    def vals(x): return [sum(v*q for v,q in zip(row,x)) for row in a]
    current=vals(p)
    close(result['currentWorstMargin'],min(current))
    current_resolve=sum(w*min(v,0.) for w,v in zip(alpha,current))
    close(result['currentResolveValue'],current_resolve)
    mm,rr=result['maxmargin'],result['resolve']
    distribution(mm['ourWitness'],m);distribution(mm['worldWitness'],n)
    distribution(rr['ourWitness'],m)
    box=rr['followWeightWitness']
    assert len(box)==n and all(math.isfinite(w) and 0<=w<=cap for w,cap in zip(box,alpha))
    mm_low=min(vals(mm['ourWitness']))
    mm_high=max(sum(a[j][i]*mm['worldWitness'][j] for j in range(n)) for i in range(m))
    rr_low=sum(w*min(v,0.) for w,v in zip(alpha,vals(rr['ourWitness'])))
    rr_high=max(sum(a[j][i]*box[j] for j in range(n)) for i in range(m))
    for claim,lo,hi in [(mm,mm_low,mm_high),(rr,rr_low,rr_high)]:
        close(claim['lower'],lo);close(claim['upper'],hi);close(claim['gap'],hi-lo)
        assert lo<=hi+1e-10
    classification=('nonnegative-root-witness' if mm_low>=1e-4 else
                    'no-nonnegative-root-policy' if mm_high<=-1e-4 else 'unresolved-near-boundary')
    assert result['classification']==classification
    close(result['resolveWitnessImprovement'],rr_low-current_resolve)
    assert result['fixedContinuationOnly'] and not result['actualGameSafetyCertified']
    assert result['objectiveIgnoresSeverityBoost']
    return classification


def run(plan_path):
    p=read(plan_path);out=ROOT/p['output'];progress=read(out/'progress.json')
    assert read(out/'protocol.json')==p
    assert progress['status']=='completed; diagnostic only'
    for name,digest in p['hashes'].items():assert sha(ROOT/name)==digest,name
    labels=['contracts','probe-0-parent','probe-0-observer','probe-1-observer','probe-1-parent',
            'game-0','game-1','game-2','game-3','analysis']
    assert [a['label'] for a in progress['attempts']]==labels
    for a in progress['attempts']:
        assert a['status']=='completed' and a['returncode']==0
        assert a['peakProcessTreeRssBytes']<6*1024**3
    contracts=read(out/'contracts/result.json')
    assert contracts['passed'] and contracts['defaultOffDelegates'] and contracts['arithmetic']['passed']
    for i in range(2):
        parent=read(out/f'probe-{i}-parent/result.json');observer=read(out/f'probe-{i}-observer/result.json')
        assert parent['passed'] and observer['passed']
        assert parent['before']==observer['before'] and parent['fingerprint']==observer['fingerprint']
        assert parent['trace']['readouts']==0 and observer['trace']['readouts']==4
    result=read(out/'analysis/result.json');gate=read(out/'gate.json')
    classified=Counter();seen=[];unavailable=[];games=[];flagged=[]
    lookup={(r['game'],r['turn']):r for r in result['findings']}
    assert len(lookup)==len(result['findings'])
    for i,spec in enumerate(p['games']):
        folder=out/f'game-{i}';summary=read(folder/'summary.json');replay=read(folder/'replay.json')
        assert all(summary[k]==v for k,v in spec.items())
        assert summary['failure'] is None and replay.get('failedSide') is None
        assert summary['plies']==len(replay['frames'])-1
        assert summary['result']==replay['result'] and summary['reason']==replay['reason']
        score=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if spec['color']=='white' else '0-1'))
        close(score,summary['score']);assert not summary['strengthEvidence']
        games.append(summary);audit=read(folder/'audit.json');assert audit['passed']
        metrics=[json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
        expected=[t for t in p['captureTurns'] if t<=len(metrics)]
        assert [c['turn'] for c in audit['captures']]==expected
        for c in audit['captures']:
            path=ROOT/c['path'];assert sha(path)==c['sha256'];obj=read(path)
            turn=c['turn'];row=metrics[turn-1];ply=row['ply']
            assert obj['decision']=={k:v for k,v in row.items() if k!='liveObjective'}
            assert obj['observation']==replay['frames'][ply][spec['color']]
            assert obj['chosen']==row['move']==replay['frames'][ply+1]['move']
            assert obj['privateInputsOnly'] and not obj['decisionChanged'] and obj['ownTurn']==turn
            assert obj['readoutSeconds']<1 and obj['maxReadoutSeconds']<.1 and c['writeSeconds']<.1
            if row['source']!='search':
                unavailable.append(dict(game=i,turn=turn,source=row['source']));continue
            key=(i,turn);r=lookup[key];seen.append(key)
            assert r['snapshotSha256']==c['sha256'] and r['blueprint']==obj['blueprint']
            assert r['iterations']==obj['last']['iterations']==row['iterations']
            assert r['treeNodes']==obj['last']['treeNodes']==row['treeNodes']
            assert len(obj['last']['ourActionValues'])==len(row['roots'])
            classified[witness(obj['last'],r)]+=1
            witness(obj['first'],r['firstCheckpoint'])
            if r['resolveWitnessImprovement']>.05:flagged.append(key)
    assert set(seen)==set(lookup) and result['unavailable']==unavailable
    assert dict(classified)==result['classifications']==gate['classifications']
    assert gate['passed'] and gate['diagnosticOnly'] and not gate['strengthEvidence'] and not gate['defaultChanged']
    assert gate['completedGames']==4 and gate['capturedSearches']==len(seen)
    assert progress['games']==games
    return dict(passed=True,pins=len(p['hashes']),processes=len(labels),games=games,
        capturedSearches=len(seen),unavailable=unavailable,classifications=dict(classified),
        rootObjectiveFlaggedEndpoints=flagged,flaggedGames=len({i for i,t in flagged}),
        followupDesignSupported=len(flagged)>=4 and len({i for i,t in flagged})>=2,
        strengthEvidence=False,defaultChanged=False,independentWitnessArithmetic=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    answer=run(args.plan)
    with args.output.open('x') as f:f.write(json.dumps(answer,indent=2)+'\n')
    print(json.dumps({k:v for k,v in answer.items() if k!='games'}))
