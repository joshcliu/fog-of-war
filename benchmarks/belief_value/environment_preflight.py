"""Check the qualified dependency inventory with the repository-owned cache."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    with compute_slot(plan['id']):
        out = ROOT / plan['output']; out.mkdir(exist_ok=False)
        save(out / 'protocol.json', plan)
        pins = dict(plan['hashes']); pins.update(plan['remoteHashes'])
        before = {n: sha(ROOT / n) for n in pins}
        save(out / 'inputs-before.json', before); assert before == pins
        failed = True
        try:
            python = ROOT / plan['python']
            assert Path(sys.executable) == python
            cache = str(ROOT / '.cache/uv')
            assert os.environ.get('UV_CACHE_DIR') == cache
            command = [str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', str(python)]
            run = subprocess.run(command, capture_output=True, text=True, timeout=30)
            save(out / 'execution.json', dict(command=command, returncode=run.returncode,
                 stdout=run.stdout, stderr=run.stderr, cache=cache))
            assert run.returncode == 0, run.stderr
            assert run.stdout == (ROOT / plan['environmentFile']).read_text()
            save(out / 'result.json', dict(passed=True, python=str(python), cache=cache,
                 environmentSha256=sha(ROOT / plan['environmentFile']),
                 packageInventoryMatched=True, fitsStarted=0, predictionsMade=0))
            failed = False
        except BaseException as error:
            save(out / 'failure.json', dict(error=repr(error))); raise
        finally:
            after = {n: sha(ROOT / n) for n in pins}
            save(out / 'inputs-after.json', after)
            save(out / 'terminal.json', dict(failed=failed or after != pins, provenancePassed=after == pins))
            assert after == pins


if __name__ == '__main__':
    main()
