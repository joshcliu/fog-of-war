"""Independent accounting/provenance review; no inference, bot, or native calls."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path):
    plan=read(plan_path); out=ROOT/plan['output']; progress=read(out/'progress.json')
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']==progress['status']=='completed' and job['returncode']==0
    assert job['planSha256']==sha(plan_path) and read(out/'protocol.json')==plan
    assert plan['registeredAt']<job['startedAt']<job['finishedAt']
    assert [a['id'] for a in progress['attempts']]==['contracts','private','audit']
    for a in progress['attempts']:
        assert a['status']=='completed' and a['returncode']==0 and a['error'] is None
        assert a['seconds']<=plan['childSeconds'] and a['peakRssBytes']<6*1024**3
    for name,digest in plan['hashes'].items():
        assert sha(ROOT/name)==digest,name
        if name.startswith('benchmarks/'): assert sha(out/'source-snapshot'/name)==digest,name
    source=read(ROOT/plan['sourceAudit'])
    assert len(source['games'])==len(plan['cases'])==15
    expected=[]
    for game,case in zip(source['games'],plan['cases'],strict=True):
        label=f"{game['arm']}-screen-{game['seed']}-{game['color']}"
        assert case['id']==label
        replay=read(ROOT/case['replay']); folder=(ROOT/case['replay']).parent
        for role,suffix in [('candidate','-metrics.jsonl'),('parent','-opponent-metrics.jsonl')]:
            path=folder/f"{game['seed']}-{game['color']}{suffix}"
            assert sha(path)==source['evidenceHashes'][str(path.relative_to(ROOT))]
            rows=[json.loads(line) for line in path.read_text().splitlines()]; side=game[role]['side']
            expected.append(dict(case=label,side=side,decisions=[dict(
                certificate={k:r[k] for k in plan['privateFields']},
                observation=replay['frames'][r['ply']][side],ownMove=r['move']) for r in rows]))
    private=read(ROOT/plan['privateInputs']); assert private=={'streams':expected}
    predictions=read(out/'private/result.json'); audit=read(out/'audit/result.json'); gate=read(out/'gate.json')
    assert sha(out/'private/result.json')==read(out/'prediction-seal.json')['sha256']
    contracts=read(out/'contracts/result.json')
    assert contracts['passed'] and contracts['existingContracts']['passed']
    assert contracts['existingContracts']['count']==19 and len(contracts['checks'])==8
    assert contracts['officialTransitions']==158 and contracts['special']==dict(castles=4,promotions=16,enPassant=2)
    assert contracts['differentialQueries']==2+8*plan['randomCyclesPerColor']
    total=exact=completed=proofs=0; draws=[]; max_clock=0; times=[]
    for stream,record in zip(expected,predictions['records'],strict=True):
        assert all(record[k]==stream[k] for k in ('case','side'))
        for item,q in zip(stream['decisions'],record['queries'],strict=True):
            assert q['ply']==item['certificate']['ply'] and q['ownMove']==item['ownMove'];total+=1
            assert q['seconds']<=plan['querySeconds']+plan['elapsedToleranceSeconds']
            if q['applicable']:
                exact+=1;completed+=q['completed'];times.append(q['seconds'])
                max_clock=max(max_clock,int(item['certificate']['roots'][0].split()[4]))
            if not q['completed']: assert not q['actions']
            for move,proof in q['actions'].items():
                proofs+=1
                if proof['upperBound']==0:
                    draws.append(dict(case=record['case'],side=record['side'],ply=q['ply'],
                        ownMove=move,reply=proof['reply'],played=move==q['ownMove']))
    required=any(all(d[k]==v for k,v in plan['requiredDevelopmentHit'].items()) for d in draws)
    assert audit['passed'] and audit['falseCertificates']==0
    for key,value in dict(queries=total,exactQueries=exact,completedExactQueries=completed,
            auditedTerminalCertificates=proofs,repetitionClaims=draws,requiredDevelopmentHit=required,
            maximumQuerySeconds=max(times,default=0)).items():
        assert audit[key]==gate[key]==value,key
    useful=required and exact==completed
    assert gate['passed']==audit['useful']==useful
    assert gate['completed'] and gate['integrityPassed'] and not gate['newGames'] and not gate['defaultChanged']
    log=(ROOT/'results/local-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    return dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(plan_path),
        reviewerSha256=sha(__file__),pins=len(plan['hashes']),queries=total,exactQueries=exact,
        completedExactQueries=completed,cancellations=exact-completed,terminalCertificates=proofs,
        falseCertificates=audit['falseCertificates'],requiredDevelopmentHit=required,gatePassed=useful,
        maximumCertifiedInputHalfmoveClock=max_clock,actualInferenceRerun=False,engineCalls=0,newGames=0,
        limitation='All input selection, counts and gate arithmetic independently checked. Recorded post-prediction audit validates the draw upper bound, including earlier terminal outcomes. Development data includes the motivating draw; no held-out strength or playing integration claimed.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=review(a.plan)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':main()
