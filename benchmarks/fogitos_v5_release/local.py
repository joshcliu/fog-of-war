"""Locked local logging contracts and immutable artifact preparation only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.fogitos_v5_release.export import export


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    def save(name, value):
        (out/name).write_text(json.dumps(value, indent=2)+'\n')
    def verify():
        for name, digest in plan['expectedFilesSha256'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    save('protocol.json', plan)
    try:
        with compute_slot(plan['id']) as fd:
            verify()
            with (out/'checks.stdout').open('x') as stdout, (out/'checks.stderr').open('x') as stderr:
                result = subprocess.run([sys.executable, ROOT/'benchmarks/fogitos_v5_release/logging_checks.py',
                    '--output', out/'logging.json'], cwd=ROOT, stdout=stdout, stderr=stderr,
                    timeout=180, pass_fds=(fd,))
            assert result.returncode == 0, 'Preserved logging contract failure'
            report = export(plan, out/'fogitos-v5.zip')
            verify()
            save('gate.json', dict(passed=True, export=report,
                logging=json.loads((out/'logging.json').read_text()),
                linuxValidated=False, arenaValidated=False, uploaded=False, strengthEvidence=False))
    except BaseException as error:
        save('failure.json', dict(error=repr(error), uploaded=False))
        raise


if __name__ == '__main__':
    main()
