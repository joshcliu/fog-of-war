"""Inventory consumed private root traces; no model fit, replay or new moves."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.compute_slot import compute_slot


def read(path):return json.loads(Path(path).read_text())
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def save(path,value):
    with Path(path).open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
def identity(value):return hashlib.sha256(json.dumps(value,separators=(',',':')).encode()).hexdigest()


def inventory(plan,out):
    old=read(ROOT/plan['oldInventory']);assert old['complete']
    assert read(ROOT/plan['oldAudit'])['passed']
    for name,digest in old['files'].items():assert sha(ROOT/name)==digest,name
    descriptors=[]
    for g in old['games']:
        side='white' if g['white'] else 'black';folder=Path(g['folder'])
        descriptors.append(dict(id='archive:'+g['id'],family='archive:'+g['group'],role='additional_fit',side=side,
            opponent=g['opponent'],folder=str(folder),telemetry=str(folder/(side+'-belief.jsonl')),
            metrics=str(folder/(side+'-metrics.jsonl')),format='belief',timingViolation=g['developmentTimingFailure']))
    for cohort in plan['recentCohorts']:
        protocol=read(ROOT/cohort['protocol']);games=[g for g in protocol['games'] if g['stage']=='population']
        assert len(games)==72
        for g in games:
            folder=Path(protocol['output'])/g['id']/'game'
            descriptors.append(dict(id=cohort['role']+':'+g['id'],family=cohort['role']+':'+g['opponent']+':'+str(g['seed']),
                role=cohort['role'],side=g['color'],opponent=g['opponent'],folder=str(folder),
                telemetry=str(folder/'candidate.jsonl'),metrics=None,format='candidate',timingViolation=False))
    assert len(descriptors)==623 and len({r['id'] for r in descriptors})==623
    result=[];contexts=roots_checked=0
    for record in descriptors:
        folder=ROOT/record['folder'];replay=read(folder/'replay.json');frames=replay['frames'];side=record['side'];white=side=='white'
        rows=[json.loads(line) for line in (ROOT/record['telemetry']).read_text().splitlines()]
        expected=list(range(0 if white else 1,len(frames)-1,2));assert [r['ply'] for r in rows]==expected
        metrics=[json.loads(line) for line in (ROOT/record['metrics']).read_text().splitlines()] if record['metrics'] else rows
        assert len(metrics)==len(rows)
        counts=Counter();eligible=[];previous=-1
        for row,metric in zip(rows,metrics):
            ply=row['ply'];view=frames[ply][side];roots=row['searchedBoards'] if record['format']=='belief' else row['roots']
            assert metric['move']==frames[ply+1]['move']
            if record['format']=='belief':
                assert row['privateInputs']==[frames[p][side] for p in range(previous+1,ply+1)]
                assert row['observation']==view and row['selected']==metric['move'] and row['stateUnchanged']
                assert roots==(metric.get('roots') or []) and (not roots or row['currentEndpoint'])
            previous=ply;counts['decisions']+=1;counts['rootEntries']+=len(roots)
            if not roots:counts['emptyRoots']+=1;continue
            assert len(roots)==len(set(roots)) and len(roots)<=32
            placements=set()
            for fen in roots:
                board=referee.FowBoard(fen)
                assert board.turn==white and referee.observation(board,white)==view,(record['id'],ply)
                placements.add(tuple((q,p.piece_type) for q,p in board.piece_map().items() if p.color!=white));roots_checked+=1
            if ply>=24 and '?' in view and len(placements)>1:
                eligible.append(ply);counts['eligibleContexts']+=1;counts['eligibleRoots']+=len(roots);contexts+=1
        moves=[f['move'] for f in frames[1:]]
        result.append(dict(**record,counts=dict(counts),eligiblePlies=eligible,
            replay=str((folder/'replay.json').relative_to(ROOT)),replaySha256=sha(folder/'replay.json'),
            telemetrySha256=sha(ROOT/record['telemetry']),fullTrajectoryHash=identity(moves),
            prefix24Hash=identity(moves[:24]) if len(moves)>=24 else None,plies=len(moves),priorEvidenceConsumed=True))
    parent={r['family']:r['family'] for r in result}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    seen={};links=[]
    for r in result:
        for label in ('fullTrajectoryHash','prefix24Hash'):
            if r[label] is None:continue
            key=(label,r[label])
            if key in seen:
                other=seen[key];a,b=find(r['family']),find(other['family'])
                if a!=b:parent[max(a,b)]=min(a,b);links.append(dict(a=r['id'],b=other['id'],kind=label))
            else:seen[key]=r
    development_components={find(r['family']) for r in result if r['role']=='development'}
    training_seen=set()
    for r in result:
        r['connectedGroup']=find(r['family']);r['eligibleForFutureFit']=r['role']!='development'
        r['exclusion']=None
        if r['eligibleForFutureFit'] and r['connectedGroup'] in development_components:
            r['eligibleForFutureFit']=False;r['exclusion']='family shares complete trajectory or first24 plies with consumed development'
        key=(r['fullTrajectoryHash'],r['side'])
        if r['eligibleForFutureFit']:
            if key in training_seen:r['eligibleForFutureFit']=False;r['exclusion']='duplicate private trajectory'
            else:training_seen.add(key)
    save(out/'inventory.json',result);save(out/'overlap-links.json',links)
    groups={}
    for role in ('additional_fit','fit','development'):
        members=[r for r in result if r['role']==role];admitted=[r for r in members if r['eligibleForFutureFit']]
        groups[role]=dict(games=len(members),opponents=dict(Counter(r['opponent'] for r in members)),
            contexts=sum(r['counts'].get('eligibleContexts',0) for r in members),
            rootEntries=sum(r['counts']['rootEntries'] for r in members),
            admissibleFitGames=len(admitted),admissibleFitContexts=sum(r['counts'].get('eligibleContexts',0) for r in admitted),
            excluded=Counter(r['exclusion'] for r in members if r['exclusion']))
    return dict(passed=True,cohorts=groups,games=len(result),compatibleRootsChecked=roots_checked,eligibleContexts=contexts,
        originalFilesVerified=len(old['files']),overlapLinks=len(links),oldTimingFailuresPreserved=sum(r['timingViolation'] for r in result),
        allConsumedData=True,newHeldOutGames=0,modelFit=False,newGame=False,sourceRolesUnchanged=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*args):raise TimeoutError('Inventory wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            result=inventory(plan,out)
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise
    finally:signal.alarm(0)


if __name__=='__main__':main()
