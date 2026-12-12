"""One bounded, preregistered retrospective audit; does not launch bots."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    with compute_slot(plan['id']) as slot:
        verify_files(plan)
        manifest = json.loads((ROOT/plan['manifest']).read_text())
        verify_files(manifest)
        save(out/'protocol.json', plan)
        save(out/'hardware.json', hardware_gate())
        save(out/'provenance.json', dict(protocolSha256=sha(args.plan), manifestSha256=sha(ROOT/plan['manifest'])))
        result = run_logged([manifest['python'], ROOT/'benchmarks/misty_guard_audit/audit.py',
            '--plan', args.plan, '--output', out/'audit.json'], out/'audit-process', 0,
            timeout=plan['maximumSeconds'], slot_fd=slot)
        save(out/'status.json', dict(completed=result['returncode']==0, result=result,
            strengthEvidence=False, gamesLaunched=0))
        if result['returncode']:
            raise RuntimeError('Saved-position audit failed; preserve and review')


if __name__ == '__main__':
    main()
