"""Three bounded private-history probes; stop on the first suspension failure."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.misty_supervised.validate import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',replays=[],strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);m=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(m)
            for f in plan['cases']:validate(json.loads((ROOT/f).read_text()))
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(ROOT/plan['baselineManifest'])))
            for i,case in enumerate(plan['cases']):
                checkpoint(status='private suspension trace',active=case)
                r=run_logged(['env',f'SUPERVISOR_STOP_TRACE={out}/trace-{i}.jsonl',m['python'],
                    ROOT/'benchmarks/misty_supervised/suspension_probe.py','--case',ROOT/case,
                    '--seed',plan['seed']+i,'--stockfish',m['stockfish'],'--output',out/f'private-{i}'],
                    out/f'process-{i}',0,timeout=300,slot_fd=fd)
                progress['replays'].append(dict(case=case,seed=plan['seed']+i,execution=r));checkpoint()
                if r['returncode']:raise RuntimeError('Suspension replay stopped; inspect owned-thread trace; no reroll')
            verify_files(plan);verify_files(m);checkpoint(status='complete; no failure reproduced; no extension')
    except BaseException as e:
        checkpoint(status='stopped; diagnostic review required',error=repr(e));raise

if __name__=='__main__':main()
