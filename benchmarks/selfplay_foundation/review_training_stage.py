"""Read-only completion review joining process, batch and checkpoint evidence."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.selfplay_foundation.league_stages import completed_row, read, sha


def dispatch_identity(root, plan_path, run_id, stage, status, correction_path=None):
    """Allow only a documented failure before stage creation, never a training reroll."""
    if correction_path is None:
        return stage['id']
    root=Path(root);correction=read(correction_path)
    if (correction.get('passed') is not True or correction['planSha256']!=sha(plan_path)
            or correction['runId']!=run_id or correction['originalJobId']!=stage['id']):
        raise ValueError('Wrong dispatch correction identity')
    for field in ('stageWasCreated','trainingGames','optimizerUpdates','seedsConsumed',
                  'sourcesChanged','modelChanged','protocolChanged','correctedManagedLock'):
        if correction.get(field) not in (False,0):raise ValueError('Correction must precede all study work')
    if correction['correctedCommand']!=stage['command']:
        raise ValueError('Dispatch correction changed the training command')
    old=next(j for j in status['jobs'] if j['id']==stage['id'])
    if old['status']!='failed' or old['exitCode']!=1 or old['processPresent'] is not False:
        raise ValueError('Original failed launch is not terminal')
    folder=root/'results/remote-jobs'/stage['id']
    expected={str((folder/n).relative_to(root)) for n in ('request.json','state.json','run.log')}
    if set(correction['failedLaunchHashes'])!=expected:
        raise ValueError('Incomplete original dispatch evidence')
    for path,digest in correction['failedLaunchHashes'].items():
        if sha(root/path)!=digest:raise ValueError('Changed failed dispatch evidence')
    if not (folder/'run.log').read_text().endswith('RuntimeError: Missing parent lock\n'):
        raise ValueError('Wrong pre-stage failure')
    original=read(folder/'request.json')
    if original['managedLock'] is not True or original['command'][-len(stage['command']):]!=stage['command']:
        raise ValueError('Wrong original lock-mode failure')
    new_id=correction['correctedJobId']
    if new_id==stage['id']:raise ValueError('Dispatch correction must preserve the failed job')
    new=next(j for j in status['jobs'] if j['id']==new_id)
    request=read(root/'results/remote-jobs'/new_id/'request.json')
    if request['managedLock'] is not False or request['gpuPilot'] is not False:
        raise ValueError('Corrected launch must hold ordinary CPU parent locks')
    if not old['completedAt']<correction['checkedAt']<new['startedAt']:
        raise ValueError('Correction must be reviewed before dispatch')
    return new_id


def review(root, plan_path, run_id, audit_path, status_path, now=None, correction_path=None):
    root=Path(root);plan_path=Path(plan_path);plan=read(plan_path);output=root/plan['output']
    specs=plan['runs'];index=next(i for i,s in enumerate(specs) if s['id']==run_id);spec=specs[index]
    stage=next(s for s in plan['stages'] if s.get('runId')==run_id and s['stage']=='train')
    status=read(status_path)
    job_id=dispatch_identity(root,plan_path,run_id,stage,status,correction_path)
    job=next(j for j in status['jobs'] if j['id']==job_id)
    if job.get('status')!='completed' or job.get('exitCode')!=0 or job.get('processPresent') is not False:
        raise ValueError('Training process is not verified successfully terminal')
    now=now or datetime.now(timezone.utc)
    age=(now-datetime.fromisoformat(status['checkedAt'])).total_seconds()
    if not 0<=age<=300:raise ValueError('Need a fresh authoritative process check')
    command=job['command'];expected=stage['command']
    if command[-len(expected):]!=expected:raise ValueError('Wrong worker command identity')
    if job['host']!='sketch5.csail.mit.edu' or job['cpuAffinity']!=plan['resources']['cpuAffinity']:
        raise ValueError('Wrong host or affinity')
    if job['addressSpaceLimitGiB']!=plan['resources']['addressSpaceGiB']:
        raise ValueError('Wrong CPU memory profile')
    if read(output/'protocol.json')!=plan:raise ValueError('Changed saved protocol')
    if (output/'gate.json').exists() and read(output/'gate.json').get('passed') is not True:
        raise ValueError('Cohort has already failed; no advancement')
    for path,digest in plan['hashes'].items():
        if sha(root/path)!=digest:raise ValueError('Changed study input: '+path)
    rows=[completed_row(root,output,plan,sha(plan_path),s) for s in specs[:index+1]]
    row=rows[-1];audit=read(audit_path)
    if not audit.get('passed') or audit['planSha256']!=sha(plan_path):raise ValueError('Wrong or failed private-batch audit')
    monitor=root/'benchmarks/selfplay_foundation/monitor_league.py'
    if audit['auditorSha256']!=sha(monitor):raise ValueError('Changed batch auditor')
    audited=next(r for r in audit['runs'] if r['id']==run_id)
    if any(audited[k]!=row[k] for k in ('updates','games','decisions')):raise ValueError('Audit does not cover the complete stage')
    batches=audited['batches'];n=0;digest=spec['warmStart']['stateDigest'];checkpoints={x['updates']:x for x in row['checkpoints']}
    if len(batches)!=row['updates'] or len(checkpoints)!=len(row['checkpoints']):raise ValueError('Incomplete/duplicate batch or checkpoint ledger')
    expected_thresholds=list(plan['training']['snapshotDecisions'])
    for i,batch in enumerate(batches,1):
        if batch['index']!=i or batch['beforeDigest']!=digest:raise ValueError('Broken update chain')
        for path,value in batch['evidenceHashes'].items():
            if sha(root/path)!=value:raise ValueError('Changed audited evidence: '+path)
        before=n;n+=batch['decisions'];digest=batch['afterDigest']
        thresholds=[t for t in expected_thresholds if before<t<=n]
        if bool(thresholds)!=(i in checkpoints):raise ValueError('Missing or extra scheduled checkpoint')
        if i in checkpoints:
            checkpoint=checkpoints[i]
            expected_path=output/run_id/f'checkpoint-{n:09d}.pt'
            if (root/checkpoint['path']).resolve()!=expected_path.resolve() or sha(expected_path)!=checkpoint['sha256']:
                raise ValueError('Checkpoint path or bytes changed')
            if checkpoint['stateDigest']!=digest or checkpoint['decisions']!=n or checkpoint['crossedDecisionThresholds']!=thresholds:
                raise ValueError('Checkpoint does not match its completed update')
    if n!=row['decisions'] or digest!=row['final']['stateDigest']:
        raise ValueError('Final checkpoint does not match the update chain')
    if n-batches[-1]['decisions']>=plan['training']['targetLearnerDecisions']:
        raise ValueError('Training continued beyond first complete target-crossing batch')
    stage_dir=output/'stages'/('train-'+run_id)
    if read(stage_dir/'contracts.json')['returncode']!=0:raise ValueError('Preflight contracts failed')
    if sha(stage_dir/'environment.txt')!=plan['runtime']['freezeSha256']:raise ValueError('Changed runtime environment')
    next_stage=plan['stages'][index+1]['id'] if index+1<len(plan['stages']) else None
    if (output/'gate.json').exists():next_stage=None
    return dict(passed=True,checkedAt=now.isoformat(),remoteVerifiedAt=status['checkedAt'],
        jobId=job['id'],runId=run_id,planSha256=sha(plan_path),privateAuditSha256=sha(audit_path),
        dispatchCorrectionSha256=sha(correction_path) if correction_path else None,
        sourcePinsVerified=len(plan['hashes']),updates=row['updates'],games=row['games'],decisions=n,
        final=row['final'],scheduledCheckpoints=row['checkpoints'],
        nextStageSubjectToFreshAdmission=next_stage,policyCalls=0,strengthEvidence=False,
        limitations='Verifies checkpoint bytes and the recorded model-digest chain; does not run tensors or evaluate policy strength. A successful training stage alone does not complete the cohort.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--run-id',required=True);parser.add_argument('--audit',type=Path,required=True)
    parser.add_argument('--remote-status',type=Path,default=Path('results/remote-status.json'))
    parser.add_argument('--dispatch-correction',type=Path,
                        help='Reviewed pre-stage launcher failure; cannot resume or reroll a training stage')
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    result=review(root,args.plan,args.run_id,args.audit,args.remote_status,correction_path=args.dispatch_correction)
    with args.output.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
