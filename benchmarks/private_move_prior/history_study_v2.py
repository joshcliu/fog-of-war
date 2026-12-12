"""Build and qualify a separate chronological advisory before fresh game data."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--phase',choices=['build','contracts']);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text());root=ROOT/plan['output']
    assert plan['status']=='registered' and plan['purpose']=='persistent-private-history-foundation'
    if a.phase=='build':
        command=[plan['compiler'],'-O2','-std=c++17',str(ROOT/'benchmarks/private_move_prior/history_kernel_v2.cpp'),'-o',str(root/'history-kernel')]
        save(a.output/'command.json',dict(command=command,compiler=subprocess.check_output([plan['compiler'],'--version'],text=True)))
        subprocess.run(command,check=True,timeout=100)
        save(a.output/'result.json',dict(passed=True,kernelSha256=sha(root/'history-kernel')));return
    if a.phase=='contracts':
        from benchmarks.private_move_prior.history_contracts_v2 import run
        save(a.output/'result.json',run(root/'history-kernel',ROOT/plan['nativePolicy'],plan['seed']));return
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT,ROOT/'vendor/mit-starter'])),
                       OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
        for phase,seconds in [('build',120),('contracts',120)]:
            folder=job.run(phase,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--phase',phase,'--output',root/phase],seconds)
            assert json.loads((folder/'result.json').read_text())['passed']
        save(root/'gate.json',dict(passed=True,protocolSha256=sha(a.plan),kernelSha256=sha(root/'history-kernel'),
            syntheticOnly=True,performanceQualified=False,playingStrengthQualified=False,automaticGames=False))


if __name__=='__main__':main()
