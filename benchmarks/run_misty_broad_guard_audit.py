"""Bounded retrospective belief audit, not a strength experiment."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    with compute_slot(plan['id']) as slot:
        verify_files(plan);manifest=json.loads((ROOT/plan['manifest']).read_text());verify_files(manifest)
        save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
        save(out/'provenance.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(ROOT/plan['manifest'])))
        result=run_logged([manifest['python'],ROOT/'benchmarks/misty_guard_audit/broad_support.py',
            '--plan',a.plan,'--output',out/'analysis'],out/'process',0,
            timeout=plan['maximumSeconds'],slot_fd=slot)
        save(out/'status.json',dict(completed=result['returncode']==0,result=result,gamesLaunched=0,strengthEvidence=False))
        if result['returncode']:raise RuntimeError('Private belief reconstruction failed; preserve and review')


if __name__=='__main__':main()
