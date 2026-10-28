"""Preserve V1, reuse its environment/model and launch the numerical repair once."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from run_depth_eval import verify_files

def main():
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise RuntimeError('Sketch5 GPU parent locks required')
    parent=ROOT/'results/sketch5-attacker-2026-10-26'
    old=json.loads((parent/'source-manifest.json').read_text());verify_files(old)
    # Preserve the exact original sources, not just their hashes.
    for relative in old['expectedFilesSha256']:
        target=parent/'source'/relative;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest()!=old['expectedFilesSha256'][relative]:
                raise ValueError('Existing V1 source archive differs')
        else:shutil.copy2(ROOT/relative,target)
    out=ROOT/'results/sketch5-attacker-v2-2026-10-26';out.mkdir(exist_ok=False)
    paths=[ROOT/'benchmarks/run_attacker_v2.py',Path(__file__),
           ROOT/'benchmarks/plans/sketch5-attacker-v2-2026-10-26.json',
           ROOT/'results/sketch5-attacker-parity-audit-2026-10-26/summary.json',
           parent/'warmstart.pt',parent/'data-manifest.json',parent/'imitation-summary.json']
    locked=dict(old['expectedFilesSha256'])
    locked.update({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    (out/'source-manifest.json').write_text(json.dumps({'expectedFilesSha256':locked},indent=2)+'\n')
    initial=json.loads((parent/'progress.json').read_text())['startedAt']
    os.environ['FOW_PILOT_STARTED']=str(datetime.fromisoformat(initial).timestamp())
    shutil.copy2(parent/'environment.txt',out/'environment.txt')
    python=ROOT/'.venv-attacker-v1/bin/python'
    current=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',str(python)],text=True)
    if current!=(parent/'environment.txt').read_text():raise ValueError('Dependency environment changed')
    os.execv(str(python),[str(python),'-u',str(ROOT/'benchmarks/run_attacker_v2.py')])

if __name__=='__main__':main()
