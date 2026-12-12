"""Private fixed-work observer qualification, followed by finite-tree analysis."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f: json.dump(x,f,indent=2);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.guard_monotonic import run as parallel
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        payload=ROOT/plan['payload'];package=read(payload/'package-manifest.json')
        for name,spec in package['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve().relative_to(ROOT))]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());hw=hardware(plan['resources'],len(plan['cases']))
        save(out/'hardware.json',hw);parallel.LANES=hw['lanes']
        slots=out/'startup-slots';slots.mkdir()
        for index in range(plan['resources']['startupSlots']):
            (slots/str(index)).touch(exist_ok=False)
        os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        began=time.monotonic();failed=True;attempts=[]
        def progress(status):
            parallel.save(out/'progress.json',dict(status=status,attempts=attempts,
                seconds=time.monotonic()-began,checkedAt=datetime.now(timezone.utc).isoformat(),
                workers=len(hw['lanes']),strengthEvidence=False))
        try:
            def execute(label,index=None,arm='observed',lane=0):
                folder=out/label
                cmd=[python,'-B',ROOT/'benchmarks/readout_response/probe.py','--plan',a.plan.resolve(),
                    '--output',folder,'--arm',arm]
                if index is not None:cmd+=['--index',str(index)]
                ex=parallel.run_logged(cmd,folder,lane,timeout=plan['caseSeconds'],slot_fd=fd)
                assert ex['returncode']==0,label+' failed'
                result=read(folder/'result.json');assert result['passed'];return result
            progress('contracts')
            from benchmarks.continual_search.startup_admission import contracts as startup_contracts
            save(out/'startup-check.json',startup_contracts(out/'startup-contracts'))
            execute('contracts')
            def run(index,lane):
                # Alternate paired order to avoid consistently favoring an arm.
                arms=['parent','observed'] if index%2==0 else ['observed','parent']
                results={arm:execute(f'case-{index:02d}-{arm}',index,arm,lane) for arm in arms}
                assert results['parent']['fixed']==results['observed']['fixed'], 'Observer changed fixed-work solve'
                result=results['observed']['analysis']
                return dict(index=index,lane=lane,ok=True,parity=True,
                    uniformGap=result['uniform']['finiteNashGap'],
                    weightedAvailable=result['lastPassWeights']['available'])
            def publish(row):attempts.append(row);progress('private paired solves and response audit')
            rows=schedule(list(range(len(plan['cases']))),hw['lanes'],run,publish)
            assert len(rows)==len(plan['cases']) and all(r['ok'] for r in rows), 'Paired audit failed'
            save(out/'gate.json',dict(passed=True,pairedCases=len(rows),fixedWorkParity=True,
                independentNativeValues=True,readOnlyState=True,perfectRecall=True,
                historicalValuesAreNotCurrentValues=True,automaticGames=False,strengthEvidence=False))
            failed=False;progress('completed')
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));progress('failed');raise
        finally:
            save(out/'inputs-after.json',verify())
            save(out/'terminal.json',dict(failed=failed,seconds=time.monotonic()-began,
                completedAt=datetime.now(timezone.utc).isoformat(),strengthEvidence=False))


if __name__=='__main__':main()
