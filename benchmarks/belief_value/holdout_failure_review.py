"""Audit the failed held-out collection without inventing missing private data."""
import argparse
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import read,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan_path=ROOT/'benchmarks/plans/sketch5-belief-value-holdout-2026-11-12-v1.json'
    plan=read(plan_path);out=ROOT/plan['output'];sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    from benchmarks.belief_value.audit import check_hashes,game
    from benchmarks.continual_search.startup_admission import audit as startup_audit
    assert {n:sha(ROOT/n)for n in plan['hashes']}==plan['hashes']
    terminal=read(out/'terminal.json');assert terminal['failed'] and terminal['provenancePassed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')
    manifest=read(out/'manifest.json');assert before==manifest['hashes'] and manifest['protocolSha256']==sha(plan_path)
    assert all(before[n]==h for n,h in (plan['hashes']|plan['remoteHashes']).items())
    progress=read(out/'progress.json');assert progress['status']=='failed' and len(progress['attempts'])==144
    failed=[x for x in progress['attempts']if not x['ok']]
    assert len(failed)==1 and failed[0]['spec']['id']=='holdout-v5-20-black'
    hw=read(out/'hardware.json');cpus=[c for lane in hw['lanes']for c in lane]
    assert len(cpus)==len(set(cpus))==4*hw['workers']
    private_turns=0;missing=[];maximum=0.;censored=0;closed=[]
    for index,spec in enumerate(plan['parents']):
        folder=out/('parents-'+spec['id']);execution=read(folder/'execution.json')
        assert execution['index']==index and execution['spec']==spec and not execution['timedOut']
        assert execution['cpus']==hw['lanes'][execution['lane']]
        assert read(folder/'process-policy.json')==dict(thpDisabled=True,state=1)
        summary=read(folder/'summary.json');replay=read(folder/'replay.json')
        assert not summary['failedSide'] and not replay.get('failedSide')
        assert all(summary[k]==v for k,v in spec.items())
        assert summary['result']==replay['result'] and summary['reason']==replay['reason']
        kinds={'white':'v5'if spec['white']else spec['opponent'],
               'black':spec['opponent']if spec['white']else'v5'}
        metrics={s:[json.loads(t)for t in(folder/(s+'-metrics.jsonl')).read_text().splitlines()]for s in kinds}
        private={};audit_kinds=dict(kinds)
        for side,kind in kinds.items():
            if kind!='v5':continue
            path=folder/(side+'-belief.jsonl')
            if spec['id']=='holdout-v5-20-black' and side=='white':
                assert not execution['ok'] and execution['returncode']==1
                assert path.read_bytes()==b'' and len(metrics[side])==60
                assert read(folder/'audit-failure.json')==dict(error="ValueError('zip() argument 2 is longer than argument 1')")
                # The generic replay auditor can still check rules and clocks
                # for this side. It must not claim to check absent samples.
                audit_kinds[side]='missing-private-stream'
                missing.append(dict(game=spec['id'],side=side,expectedRecords=60,actualRecords=0,
                    expectedBytes=metrics[side][-1]['beliefLogging']['bufferBytes']))
            else:private[side]=check_hashes(path,metrics[side])
            for row in metrics[side]:
                ply=row['ply'];frames=replay['frames'];i=0 if side=='white'else 1
                clock=frames[ply]['clocks'][i];charged=clock+2.-frames[ply+1]['clocks'][i]
                assert math.isclose(row['inputClockSeconds'],clock,abs_tol=2e-6)
                assert row['includingLoggingSeconds']<=row['budgetSeconds']+.25
                assert -.02<=charged-row['includingLoggingSeconds']<=2.
                assert row['beliefLogging']['seconds']<=.05
                maximum=max(maximum,row['beliefLogging']['seconds'])
        checked=game(replay,metrics,private,audit_kinds,plan)
        private_turns+=checked['loggedDecisions'];censored+=checked['censored']
        if execution['ok']:
            assert execution['returncode']==0
            prior=read(folder/'audit.json');assert all(prior[k]==v for k,v in checked.items())
        closed.append(folder/'startup-admission.jsonl')
    assert len(missing)==1
    report=dict(study=plan['id'],completedGames=144,completePrivateGames=143,
        studyPassed=False,modelAdmission=False,allPrivateRecordsPresent=False,
        availableEvidenceAuditPassed=True,rulesPrivateViewsAndClocksPassed=True,
        missingPrivateStreams=missing,privateRecordsAudited=private_turns,
        maxLoggingSeconds=maximum,censoredGames=censored,forfeits=0,
        localPins=len(plan['hashes']),remotePins=len(before),provenancePassed=True,
        startup=startup_audit(closed,2),strengthEvidence=False,
        sourceSha256=sha(Path(__file__)),protocolSha256=sha(plan_path))
    save(a.output,report)
    print(json.dumps({k:v for k,v in report.items()if k!='startup'},indent=2))


if __name__=='__main__':main()
