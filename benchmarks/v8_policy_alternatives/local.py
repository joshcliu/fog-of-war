import json
from pathlib import Path
import sys
import tempfile
from benchmarks.compute_slot import compute_slot
from benchmarks.v8_policy_alternatives.build import ROOT,build
from benchmarks.v8_policy_alternatives.design import PROBE
from benchmarks.v8_policy_alternatives.probe import probe
from benchmarks.v8_sighting_preparation.study import scorer_env,check_native

if __name__=='__main__':
    plan=json.loads(PROBE.read_bytes())
    out=ROOT/'results'/PROBE.stem
    out.mkdir(exist_ok=False)
    with compute_slot('Frozen private decisions, v8 policy candidates'),tempfile.TemporaryDirectory() as tmp:
        scratch=Path(tmp);receipt=build(scratch)
        engine=ROOT/'results/arena-openings-v1/reference/assets/stockfish14'
        from benchmarks.v8_sighting_preparation.package import BUILD
        import subprocess
        original=scratch/'original'
        subprocess.run(['c++','-O3','-std=c++17','-pthread',BUILD/'sources/brain.cpp','-o',original],check=True)
        env=scorer_env(ROOT,Path(sys.executable))|{'FOGITOS_EXACT_BELIEF':'1'}
        env['FOW_PRIOR_MODEL']=str(ROOT/plan['frozenExperiment']/'model')
        receipt['parity']={s:check_native(s,[(b,engine,env) for b in (original,scratch/'brain')]) for s in ('white','black')}
        (out/'build.json').write_text(json.dumps(receipt,indent=2)+'\n')
        result=probe(plan,scratch,engine,Path(sys.executable))
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
        print(result['measures'],result['eligible'],flush=True)
