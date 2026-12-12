"""Collect the preregistered grouped action-value corpus; no automatic fitting."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import time
import shutil

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.private_checkpoint.study import save,sha
from benchmarks.action_value.storage import read,compact,contracts as storage_contracts
from benchmarks.paired_advantage.partition import partition,contracts as partition_contracts

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args();plan=read(a.plan)
    assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.continual_search.startup_admission import contracts
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.guard_monotonic_games import run as parallel
    from benchmarks.stateful_actions.worker import alternative
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']};payload=ROOT/plan['payload']
        for name,spec in read(payload/'package-manifest.json')['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve())]=sha(python)
        learning_python=ROOT/plan['learningPython'];pins[str(learning_python.resolve())]=sha(learning_python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());save(out/'manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        slots=out/'startup-slots';slots.mkdir()
        for i in range(2):(slots/str(i)).touch(exist_ok=False)
        attempts=[];started=time.monotonic();failed=True
        def progress(status):
            parallel.save(out/'progress.json',dict(status=status,attempts=attempts,workers=len(hw['lanes']),
                checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,strengthEvidence=False))
        def run(spec,lane):
            folder=out/spec['label']
            cmd=[python,'-B',ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,'-B','-u',
                ROOT/'benchmarks/action_value/worker_v2.py','--plan',a.plan.resolve(),'--output',folder,
                '--index',str(spec['index']),'--stage',spec['stage']]
            if spec['stage']=='rollout':cmd+=['--action',str(spec['action']),'--repeat',str(spec['repeat'])]
            assert shutil.disk_usage(ROOT).free >= plan['resources']['diskReserveGiB']*1024**3, 'Disk reserve reached; stop new admissions'
            before=os.getloadavg()
            ex=parallel.run_logged(cmd,folder,lane,timeout=plan['parentSeconds'] if spec['stage']=='parent' else plan['rolloutSeconds'],slot_fd=fd)
            record=dict(spec=spec,lane=lane,cpus=hw['lanes'][lane],command=list(map(str,cmd)),seconds=ex['elapsedSeconds'],
                returncode=ex['returncode'],peakProcessTreeRssBytes=ex['peakProcessTreeRssBytes'],loadBefore=before,loadAfter=os.getloadavg(),ok=ex['returncode']==0)
            if record['ok']:
                assert read(folder/'result.json')['passed']
                record['compression']=compact(folder)
            save(folder/'attempt.json',record)
            return record
        def stage(specs,label):
            progress(label)
            def publish(row):attempts.append(row);progress(label)
            rows=schedule(specs,hw['lanes'],run,publish)
            assert len(rows)==len(specs) and all(r['ok'] for r in rows),label+' failed; no retries'
        try:
            qualification=read(ROOT/plan['qualificationReview'])
            assert qualification['passed'] and qualification['freshPairs']==8
            assert qualification['ordinaryDecisionsMatched']==390 and qualification['developmentRestoredFollowups']==2
            qualified_plan=read(ROOT/plan['qualificationPlan'])
            for name in ('benchmarks/action_value/capacity_actor.py','benchmarks/action_value/capacity_client.py',
                         'benchmarks/action_value/capacity_completion.py'):
                assert qualified_plan['hashes'][name]==pins[name]
            from benchmarks.action_value.capacity_audit_contracts import contracts as audit_contracts
            save(out/'capacity-audit-contracts.json',audit_contracts(out/'capacity-audit-fixture'))
            # The alternative selector uses private search output, not truth.
            example=dict(move='a1a2',state=dict(legal=['a1a2','a1b1','a1c1']),fixed=dict(
                policy={'a1a2':.5,'a1b1':.3,'a1c1':.2,'h8h1':1.},values={'a1a2':0.,'a1b1':.1,'a1c1':.9,'h8h1':1.}))
            assert alternative(example)=='a1b1'
            example['fixed']['policy']['a1b1']=.2;assert alternative(example)=='a1c1'
            save(out/'storage-check.json',storage_contracts(out/'storage-contracts'))
            save(out/'partition-check.json',partition_contracts())
            save(out/'startup-check.json',contracts(out/'startup-contracts'))
            preflight=parallel.run_logged([ROOT/plan['learningPython'],'-B','-u',ROOT/'benchmarks/paired_advantage/contracts.py',
                '--plan',a.plan.resolve(),'--output',out/'objective-contracts'],out/'feature-preflight',0,timeout=180,slot_fd=fd)
            assert preflight['returncode']==0, 'Private feature/objective contracts failed'
            save(out/'feature-check.json',json.loads((out/'feature-preflight/stdout.txt').read_text()))
            stage([dict(label=f'parent-{i:02d}',index=i,stage='parent') for i in range(len(plan['cases']))],'parents and exact two-player qualification')
            parents=[read(out/f'parent-{i:02d}/result.json') for i in range(len(plan['cases']))]
            eligible=[i for i,r in enumerate(parents) if r['eligible']]
            grouping=partition(plan,out,parents);save(out/'partition.json',grouping)
            assert grouping['passed'], 'Too few eligible independent groups; no replacements'
            selected=eligible  # All eligible continuations retained, including sealed evaluation exclusions.
            assert sum(len(parents[i]['qualification']) for i in selected)>=6,'Insufficient exact continuation qualification'
            selection=dict(passed=True,eligible=eligible,selected=selected,allParentResults=parents,
                parents={str(i):sha(out/f'parent-{i:02d}/parent.json') for i in selected})
            save(out/'selection.json',selection)
            specs=[]
            for j in range(plan['repeats']):
                for i in selected:
                    for k in ((0,1) if (i+j)%2==0 else (1,0)):
                        specs.append(dict(label=f'rollout-{i:02d}-{j}-{k}',index=i,stage='rollout',repeat=j,action=k))
            save(out/'continuation-tasks.json',specs);stage(specs,'paired continuations')
            rows=[]
            for spec in specs:
                r=read(out/spec['label']/'result.json')
                rows.append(dict(label=spec['label'],index=r['index'],repeat=r['repeat'],actionIndex=r['actionIndex'],action=r['action'],futureSeed=r['futureSeed'],result=r['result'],reason=r['reason'],censored=r['censored'],sources=r['sourceCounts']))
            save(out/'collection.json',dict(passed=True,parents=len(selected),rollouts=len(rows),terminal=sum(not r['censored'] for r in rows),censored=sum(r['censored'] for r in rows),results=rows,strengthEvidence=False,modelTrained=False,competitiveClock=False,trainingRequiresIndependentAudit=True))
            failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            save(out/'inputs-after.json',verify());progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=True,seconds=time.monotonic()-started,
                completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))

if __name__=='__main__':main()
