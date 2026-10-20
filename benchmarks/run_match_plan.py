"""Run an explicit, ordered experiment plan one match batch at a time."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text())
    for job in plan['jobs']:
        output=ROOT/job['output']
        if output.exists():
            if not args.resume:raise ValueError(f'Existing output: {output}')
            summary=json.loads((output/'summary.json').read_text())
            if len(summary['games']) != job['games']:raise ValueError(f'Incomplete batch: {output}')
            print('Completed:',job['name'],flush=True);continue
        command=[sys.executable,str(ROOT/'benchmarks/reference_match.py'),*job['args'],'--output',str(output)]
        print('Running:',job['name'],flush=True)
        result=subprocess.run(command,cwd=ROOT)
        # The harness exits 1 for scored forfeits. Preserve and continue those.
        if not (output/'summary.json').exists():raise RuntimeError(f'Batch failed: {job["name"]}')
        completed=json.loads((output/'summary.json').read_text())
        if len(completed['games'])!=job['games']:raise RuntimeError(f'Incomplete batch: {job["name"]}')
        print('Finished:',job['name'],'exit',result.returncode,flush=True)


if __name__=='__main__':main()
