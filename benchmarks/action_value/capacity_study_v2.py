"""Collector-only repair qualification; never resumes the failed corpus."""
import argparse
from datetime import datetime,timezone
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.private_checkpoint.study import read,save,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.action_value.capacity_review_v2 import review

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']}
        def verify():
            actual={n:sha(ROOT/n) for n in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify())
        hw=hardware(plan['resources'],16);save(out/'hardware.json',hw);parallel.LANES=hw['lanes']
        os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        slots=out/'startup-slots';slots.mkdir()
        for i in range(2):(slots/str(i)).touch(exist_ok=False)
        attempts=[];failed=True;started=time.monotonic()
        def progress(status):parallel.save(out/'progress.json',dict(status=status,attempts=attempts,
            checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
        def run(spec,lane):
            folder=out/spec['label'];python=ROOT/plan['python']
            cmd=[python,'-B',ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,'-B','-u',
                ROOT/'benchmarks/action_value/capacity_worker.py','--plan',a.plan.resolve(),'--output',folder,
                '--stage','parent','--index',str(spec['index']),'--arm',spec['arm']]
            ex=parallel.run_logged(cmd,folder,lane,timeout=600,slot_fd=fd)
            record=dict(spec=spec,lane=lane,cpus=hw['lanes'][lane],seconds=ex['elapsedSeconds'],
                returncode=ex['returncode'],peakProcessTreeRssBytes=ex['peakProcessTreeRssBytes'],ok=ex['returncode']==0)
            save(folder/'attempt.json',record);return record
        def publish(row):attempts.append(row);progress('qualification')
        try:
            progress('qualification')
            rows=schedule(plan['tasks'],hw['lanes'],run,publish)
            assert len(rows)==len(plan['tasks']) and all(r['ok'] for r in rows),'Qualification failed; no rerolls'
            save(out/'review.json',review(plan,terminal_required=False));failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            save(out/'inputs-after.json',verify());progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=True,seconds=time.monotonic()-started,
                completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))

if __name__=='__main__':main()
