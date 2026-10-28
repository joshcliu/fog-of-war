"""Isolated GPU dependencies and one bounded pilot. Invoked by --gpu-pilot worker."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'results/sketch5-attacker-2026-10-26'


def main():
    if os.uname().nodename != 'sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT') != '1':
        raise SystemExit('Requires Sketch5 GPU worker and its source/compute locks')
    OUT.mkdir(exist_ok=False)
    os.environ['FOW_PILOT_STARTED'] = str(time.time())
    paths = [ROOT/'benchmarks/plans/sketch5-attacker-2026-10-26.json', Path(__file__),
             ROOT/'benchmarks/run_attacker_study.py', ROOT/'tests/test_attacker.py',
             ROOT/'scripts/remote_worker.py', ROOT/'scripts/remote_compute.py',
             ROOT/'vendor/mit-starter/referee.py', ROOT/'vendor/mit-starter/uniform_random.py']
    paths += list((ROOT/'research/attacker').glob('*.py'))
    (OUT/'source-manifest.json').write_text(json.dumps({'expectedFilesSha256': {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}, indent=2)+'\n')
    (OUT/'progress.json').write_text(json.dumps({'status':'installing isolated GPU dependencies',
        'startedAt':datetime.now(timezone.utc).isoformat(), 'promotion':False})+'\n')
    uv = ROOT/'.tools/bin/uv'; venv = ROOT/'.venv-attacker-v1'; python = venv/'bin/python'
    if venv.exists(): raise ValueError('Pilot environment already exists; inspect instead of overwriting')
    subprocess.run([str(uv), 'venv', '--python', '/usr/bin/python3', str(venv)], check=True, timeout=120)
    subprocess.run([str(uv), 'pip', 'install', '--python', str(python), 'torch==2.9.1',
        '--index-url', 'https://download.pytorch.org/whl/cu128'], check=True, timeout=1800)
    subprocess.run([str(uv), 'pip', 'install', '--python', str(python), 'numpy==2.2.6', 'chess==1.11.2'],
        check=True, timeout=600)
    freeze = subprocess.check_output([str(uv), 'pip', 'freeze', '--python', str(python)], text=True)
    (OUT/'environment.txt').write_text(freeze)
    os.execv(str(python), [str(python), '-u', str(ROOT/'benchmarks/run_attacker_study.py')])


if __name__ == '__main__':
    try: main()
    except BaseException as error:
        if OUT.exists():
            (OUT/'setup-failure.json').write_text(json.dumps({'error':repr(error),
                'time':datetime.now(timezone.utc).isoformat()})+'\n')
        raise
