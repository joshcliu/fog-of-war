"""Mechanism and default-off/opt-in V7 fixed-work parity before any games."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text());m=json.loads(a.manifest.read_text())
    baseline=json.loads((ROOT/plan['baselineManifest']).read_text());a.output.mkdir(parents=True,exist_ok=False)
    def run(cmd,label):
        r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=180)
        (a.output/(label+'.stdout')).write_text(r.stdout);(a.output/(label+'.stderr')).write_text(r.stderr)
        assert r.returncode==0,r.stderr[-3000:];return r
    run([m['python'],ROOT/'benchmarks/misty_coalesced_kluss/native_checks.py',a.output/'native.json',plan['diagnosticSeed']],'native')
    native=json.loads((a.output/'native.json').read_text());assert native['passed']
    parity=[]
    for seed in range(plan['diagnosticSeed'],plan['diagnosticSeed']+2):
        rows=[]
        for label,manifest,extra in [('frozen',baseline,[]),('new-default-off',m,[]),('new-opt-in',m,['--coalesced-kluss'])]:
            r=run([manifest['python'],ROOT/'benchmarks/misty_coalesced_kluss/fixed_probe.py',
                '--stockfish',manifest['stockfish'],'--case',ROOT/plan['parityCase'],'--seed',seed,*extra],f'{seed}-{label}')
            rows.append(json.loads(r.stdout.strip().splitlines()[-1]))
        assert rows[0]==rows[1]==rows[2],'fixed-work policy/RNG/risk mismatch'
        parity.append(dict(seed=seed,matched=True,roots=rows[0]['roots'],iterations=rows[0]['iterations']))
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True,parity=parity,native=native),indent=2)+'\n')

if __name__=='__main__':main()
