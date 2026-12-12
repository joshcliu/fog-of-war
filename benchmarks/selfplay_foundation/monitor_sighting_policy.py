"""Read-only audit of closed sighting-policy batches, without model inference."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from research.selfplay.league import allocate
from benchmarks.selfplay_foundation.audit_league import audit_collection


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())


def audit(plan_path):
    plan=read(plan_path);folder=ROOT/plan['output'];progress=read(folder/'progress.json')
    assert read(folder/'protocol.json')==plan
    for path,value in plan['hashes'].items():assert sha(ROOT/path)==value,path
    assert read(folder/'contracts.json')['returncode']==0
    assert not (folder/'failure.json').exists(),'Study failed; review partial evidence separately'
    rows=[];evidence={}
    for row in progress['runs']:
        spec=next(s for s in plan['runs'] if s['id']==row['id'])
        rng=np.random.default_rng(spec['allocationSeed']);digest=row['initialStateDigest'];decisions=0;games=0;points=0.
        for i in range(1,row['updates']+1):
            batch=folder/row['id']/f'batch-{i:05d}'
            seeds=list(range(spec['gameSeedStart']+(i-1)*64,spec['gameSeedStart']+i*64))
            matches=allocate(seeds,plan['training']['pastPairs'],['parent'],rng)
            request=read(batch/'request.json')
            assert request['matches']==[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in matches]
            collection=read(batch/'collection.json');update=read(batch/'update.json')
            assert request['behaviorDigest']==collection['behaviorDigest']==update['beforeDigest']==digest
            expected={k:digest if k=='current' else plan['parent']['stateDigest'] for k in collection['opponentDigests']}
            replay=audit_collection(collection,request['matches'],digest,expected)
            assert replay==read(batch/'private-audit.json')
            assert update['decisions']==collection['learnerDecisions']==update['behaviorAudit']['decisions']
            assert update['optimizerSteps']==sum(m['applied'] for m in update['minibatches'])>0
            assert all(math.isfinite(v) for m in update['minibatches'] for v in m.values() if isinstance(v,float))
            behavior=update['behaviorAudit'];assert max(behavior['maxLogprobError'],behavior['maxValueError'])<=behavior['tolerance']
            assert decisions<plan['training']['targetLearnerDecisions'],'Continued past registered budget crossing'
            decisions+=replay['privateDecisions'];games+=replay['games'];points+=replay['points'];digest=update['afterDigest']
            assert digest!=update['beforeDigest']
            for path in batch.iterdir():
                if path.is_file():evidence[str(path.relative_to(ROOT))]=sha(path)
        assert (decisions,games)==(row['decisions'],row['games'])
        if row['updates']:
            parity=folder/row['id']/'initial-parity.json';assert read(parity)['passed'];evidence[str(parity.relative_to(ROOT))]=sha(parity)
        if row.get('targetReached'):
            assert decisions>=plan['training']['targetLearnerDecisions']
            assert (row['cacheWeightNorm']>0)==spec['useSightings']
            assert row['final']['stateDigest']==digest and sha(ROOT/row['final']['path'])==row['final']['sha256']
            assert read(folder/row['id']/'summary.json')==row
        rows.append(dict(id=row['id'],updates=row['updates'],games=games,decisions=decisions,
            trainingPoints=points,targetReached=row.get('targetReached',False),final=row.get('final')))
    for path,value in plan['hashes'].items():assert sha(ROOT/path)==value,path
    return dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(plan_path),
        auditorSha256=sha(__file__),sourcePinsVerified=len(plan['hashes']),runs=rows,evidenceHashes=evidence,
        policyCalls=0,newGames=0,strengthEvidence=False,
        limitations='Closed allocation, private-game transcript, stored behavior audit, finite optimizer and digest-chain checks. Does not retrain updates or independently replay intermediate neural weights; only fixed final models can be independently replayed afterward.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=audit(a.plan)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='evidenceHashes'},indent=2))


if __name__=='__main__':main()
