import argparse
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_pc_profile.sampler import fixtures

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text());m=json.loads(a.manifest.read_text())
    a.output.mkdir(parents=True,exist_ok=False)
    fixtures(m['profiler'],a.output/'fixtures.json')
    parity=[]
    for seed in range(plan['diagnosticSeed'],plan['diagnosticSeed']+2):
        values=[]
        for enabled in (False,True):
            label='sampled' if enabled else 'frozen'
            probe='misty_pc_profile' if enabled else 'misty_coalesced_kluss'
            cmd=[m['python'],str(ROOT/f'benchmarks/{probe}/fixed_probe.py'),'--case',str(ROOT/plan['parityCase']),
                '--seed',str(seed),'--stockfish',m['stockfish'],'--coalesced-kluss']
            if enabled:cmd+=['--profiler',m['profiler'],'--profile-output',str(a.output/f'{seed}-profile.json')]
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
            (a.output/f'{seed}-{label}.stdout').write_text(r.stdout)
            (a.output/f'{seed}-{label}.stderr').write_text(r.stderr)
            assert r.returncode==0,r.stderr[-3000:]
            values.append(json.loads(r.stdout.strip().splitlines()[-1]))
        assert values[0]==values[1], 'sampling changed fixed-work decisions'
        assert values[0]['roots']==32 and values[0]['iterations']==8
        parity.append(dict(seed=seed,matched=True))
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True,parity=parity,strengthEvidence=False),indent=2)+'\n')

if __name__=='__main__':main()
