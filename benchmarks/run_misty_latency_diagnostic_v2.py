"""One locked frozen-V5 profiling pass; no candidate mutation or strength games."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    with compute_slot(plan['id']) as fd:
        verify_files(plan);manifest=json.loads((ROOT/plan['manifest']).read_text());verify_files(manifest)
        save(out/'hardware.json',hardware_gate());save(out/'protocol.json',plan)
        save(out/'provenance.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(ROOT/plan['manifest'])))
        results=[]
        for i,case in enumerate(plan['cases']):
            name=Path(case).stem
            save(out/'progress.json',dict(status='profiling',case=name,completed=len(results)))
            r=run_logged([manifest['python'],ROOT/'benchmarks/misty_latency_v2/trace.py',
                '--plan',a.plan,'--case',ROOT/case,'--stockfish',manifest['stockfish'],
                '--seed',plan['seed']+i,'--output',out/name],out/(name+'-process'),0,
                timeout=plan['perCaseTimeout'],slot_fd=fd)
            if r['returncode']:
                save(out/'progress.json',dict(status='failed; no retries',case=name,execution=r))
                raise RuntimeError('Profiling infrastructure failure; preserve evidence')
            results.append(json.loads((out/name/'summary.json').read_text()))
        verify_files(manifest);verify_files(plan)
        save(out/'progress.json',dict(status='complete; diagnostic only',results=results,strengthEvidence=False))

if __name__=='__main__':main()
