"""Allocator identity, exact-source delta, fixed-work parity, private validity."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());m=json.loads(a.manifest.read_text());old=json.loads((ROOT/plan['baselineManifest']).read_text())
    a.output.mkdir(parents=True,exist_ok=False)
    def run(cmd,name,timeout=180):
        r=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=timeout)
        (a.output/(name+'.stdout')).write_text(r.stdout);(a.output/(name+'.stderr')).write_text(r.stderr)
        if r.returncode:raise RuntimeError(name+' failed: '+r.stderr[-2000:])
        return r
    run([m['python'],'-c','import fow_rust; assert fow_rust.research_allocator()=="system"; print("system allocator verified")'],'identity')
    def sources(path):
        return {str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*')
                if p.is_file() and not any(x in p.parts for x in ('target','__pycache__')) and '.egg-info' not in str(p)}
    left=sources(Path(old['source']));right=sources(Path(m['source']))
    assert left.keys()==right.keys(),'Unexpected source file-set change'
    changes=[k for k in left if left[k]!=right[k]];assert changes==['fow_rust/src/lib.rs'],changes
    text=left[changes[0]].decode().replace('static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;',
        'static GLOBAL: std::alloc::System = std::alloc::System;')
    text=text.replace('/// Hello-world ping; verifies the wheel is loaded.',
        '#[pyfunction]\nfn research_allocator() -> &\'static str { "system" }\n\n/// Hello-world ping; verifies the wheel is loaded.')
    text=text.replace('m.add_function(wrap_pyfunction!(ping, m)?)?;',
        'm.add_function(wrap_pyfunction!(ping, m)?)?;\n    m.add_function(wrap_pyfunction!(research_allocator, m)?)?;')
    assert text.encode()==right[changes[0]],'Unintended native source change'
    run([m['python'],ROOT/'benchmarks/misty_coalesced_kluss/native_checks.py',a.output/'native.json',plan['diagnosticSeed']],'native')
    native=json.loads((a.output/'native.json').read_text());assert native['passed']
    pairs=[]
    for i in range(2):
        seed=plan['diagnosticSeed']+i;results=[]
        for label,manifest in ([('frozen',old),('system',m)] if i%2==0 else [('system',m),('frozen',old)]):
            r=run([manifest['python'],ROOT/'benchmarks/misty_coalesced_kluss/fixed_probe.py','--stockfish',manifest['stockfish'],
                   '--case',ROOT/plan['parityCase'],'--seed',seed,'--coalesced-kluss'],f'{seed}-{label}')
            results.append(json.loads(r.stdout.strip().splitlines()[-1]))
        assert results[0]==results[1],'Allocator changed fixed-work policy/RNG/risk values'
        pairs.append(dict(seed=seed,matched=True))
    private=[]
    for i,case in enumerate(plan['privateCases']):
        output=a.output/f'private-{i}'
        run([m['python'],ROOT/'benchmarks/misty_system_allocator/probe.py','--stockfish',m['stockfish'],
             '--case',ROOT/case,'--seed',plan['privateSeed']+i,'--output',output],f'private-{i}-process',300)
        row=json.loads((output/'summary.json').read_text());private.append(row)
        assert row['emergencies']==0,'Private validity gate failed'
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True,sourceChanges=changes,parity=pairs,private=private,
        native=native,strengthEvidence=False,allocatorBenefitProven=False),indent=2)+'\n')

if __name__=='__main__':main()
