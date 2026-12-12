"""Parallel continuation collection with unchanged qualified actor/referee code."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(x,f,indent=2);f.write('\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.continual_search.startup_admission import contracts
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.guard_monotonic_games import run as parallel
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        payload=ROOT/plan['payload'];package=read(payload/'package-manifest.json')
        for name,spec in package['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve())]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify())
        save(out/'manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        admission=out/'startup-slots';admission.mkdir()
        for i in range(2):(admission/str(i)).touch(exist_ok=False)
        attempts=[];began=time.monotonic();failed=True
        def progress(status):
            parallel.save(out/'progress.json',dict(status=status,attempts=attempts,
                checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-began,
                workers=len(hw['lanes']),strengthEvidence=False))
        def run(spec,lane):
            folder=out/spec['label'];load=os.getloadavg()
            cmd=[python,'-B','-u',ROOT/'benchmarks/continuation_value/worker_v3.py',
                '--plan',a.plan.resolve(),'--output',folder,'--index',str(spec['index']),'--admission',admission]
            if spec['preflight']:cmd+=['--preflight']
            else:cmd+=['--action',spec['action'],'--seed',str(spec['seed'])]
            ex=parallel.run_logged(cmd,folder,lane,
                timeout=plan['qualificationSeconds'] if spec['preflight'] else plan['rolloutSeconds'],slot_fd=fd)
            record=dict(spec=spec,lane=lane,cpus=hw['lanes'][lane],command=list(map(str,cmd)),
                seconds=ex['elapsedSeconds'],returncode=ex['returncode'],timedOut=False,
                peakProcessTreeRssBytes=ex['peakProcessTreeRssBytes'],loadBefore=load,
                loadAfter=os.getloadavg(),ok=ex['returncode']==0)
            save(folder/'attempt.json',record)
            if record['ok']:assert read(folder/'result.json')['passed']
            return record
        def stage(specs,label):
            progress(label)
            def publish(row):attempts.append(row);progress(label)
            rows=schedule(specs,hw['lanes'],run,publish)
            assert len(rows)==len(specs) and all(r['ok'] for r in rows),label+' failed; no retries or new admissions'
        try:
            save(out/'startup-check.json',contracts(out/'startup-contracts'))
            stage([dict(label=f'qualification-{i}',index=i,preflight=True) for i in range(len(plan['cases']))],'qualifying')
            save(out/'qualification.json',dict(passed=True,cases=len(plan['cases'])))
            specs=[]
            # Seed-major interleaving: do not finish all repeats of early parents
            # before other parents; every prospective task is still run once.
            for j in range(8):
                for i,case in enumerate(plan['cases']):
                    order=(0,1) if (i+j)%2==0 else (1,0)
                    for k in order:
                        specs.append(dict(label=f'rollout-{i}-{j}-{k}',index=i,preflight=False,
                            action=case['actions'][k],seed=case['rolloutSeeds'][j]))
            save(out/'continuation-tasks.json',specs);stage(specs,'continuations')
            rows=[read(out/s['label']/'result.json') for s in specs]
            save(out/'collection.json',dict(passed=True,rollouts=len(rows),
                terminal=sum(not r['censored'] for r in rows),censored=sum(r['censored'] for r in rows),
                results=[dict(label=s['label'],case=r['case'],action=r['action'],seed=r['seed'],
                    result=r['result'],reason=r['reason'],censored=r['censored']) for s,r in zip(specs,rows,strict=True)],
                strengthEvidence=False,modelTrained=False))
            failed=False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            save(out/'inputs-after.json',verify());progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=True,seconds=time.monotonic()-began,
                completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))


if __name__=='__main__':main()
