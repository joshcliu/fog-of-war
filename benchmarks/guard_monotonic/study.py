"""Source/compute-owned parallel component diagnostic, without playing games."""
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
    with p.open('x')as f:json.dump(x,f,indent=2);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.guard_monotonic import run as parallel
    with compute_slot(plan['id'])as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        payload=ROOT/plan['payload'];package=read(payload/'package-manifest.json')
        for name,spec in package['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve().relative_to(ROOT))]=sha(python)
        def verify():
            actual={p:sha(ROOT/p)for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());hw=hardware(plan['resources'],plan['resources']['maximumWorkers'])
        save(out/'hardware.json',hw);parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes']for c in lane})
        began=time.monotonic();failed=True;attempts=[]
        def progress(status):
            parallel.save(out/'progress.json',dict(status=status,attempts=attempts,seconds=time.monotonic()-began,
                checkedAt=datetime.now(timezone.utc).isoformat(),workers=len(hw['lanes'])))
        try:
            def execute(label,index=None,lane=0):
                folder=out/label
                command=[python,'-B',ROOT/'benchmarks/guard_monotonic/probe.py',
                    '--plan',a.plan.resolve(),'--output',folder]
                if index is not None:command+=['--index',str(index)]
                ex=parallel.run_logged(command,folder,lane,timeout=plan['caseSeconds'],slot_fd=fd)
                assert ex['returncode']==0,label+' failed'
                result=read(folder/'result.json');assert result['passed'];return result
            progress('synthetic contracts');contracts=execute('contracts');count=len(read(ROOT/plan['inputs'])['cases'])
            def run(index,lane):
                execute(f'case-{index:03d}',index,lane)
                return dict(index=index,lane=lane,ok=True)
            def publish(row):attempts.append(row);progress('private component comparisons')
            rows=schedule(list(range(count)),hw['lanes'],run,publish)
            assert len(rows)==count and all(r['ok']for r in rows),'Private component comparison failure'
            changed=adverse=fixed=0
            for index in range(count):
                result=read(out/f'case-{index:03d}'/'result.json')
                for row in result['rows']:
                    bad=row['risks']['parent']['fraction']>result['inputRisk']['fraction']+1e-12
                    adverse+=bad
                    fixed+=bad and row['risks']['on']['fraction']<=result['inputRisk']['fraction']+1e-12
                    changed+=row['arms']['on']['move']!=row['arms']['parent']['move']
            passed=adverse>=1 and fixed==adverse
            save(out/'gate.json',dict(completed=True,passed=passed,privateContexts=count,
                comparisons=2*count,parentAdverseRedirects=adverse,correctedAdverseRedirects=fixed,
                changedMoves=changed,syntheticComparisons=contracts['comparisons'],
                defaultOffParity=True,monotonicRisk=True,cancellationRestoresRng=True,
                strengthEvidence=False,automaticGames=False,defaultChanged=False))
            failed=False;progress('completed')
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));progress('failed');raise
        finally:
            after=verify();save(out/'inputs-after.json',after)
            save(out/'terminal.json',dict(failed=failed,seconds=time.monotonic()-began,
                completedAt=datetime.now(timezone.utc).isoformat(),strengthEvidence=False))


if __name__=='__main__':main()
