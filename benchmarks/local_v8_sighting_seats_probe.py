"""Local mechanism check on all 12 previously registered private decisions."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_tactical_sampler.verify_release import Worker, scorer_env, wire
from benchmarks.v8_sighting_both_seats import package,register


def main():
    dest=ROOT/'results/local-v8-sighting-both-seats-2026-11-25-v1.json'
    if sys.platform!='darwin' or dest.exists():raise ValueError('Requires a Mac and an unused result path')
    inputs=ROOT/'benchmarks/plans/sketch5-v7-sighting-matched-depth-300-2026-11-24-v1.json'
    plan=json.loads(inputs.read_bytes())
    source=ROOT/'dist/research'/package.NAMES['candidate']
    digest=package.sha(source.read_bytes())
    assert digest==json.loads(register.PLAN.read_bytes())['packages']['candidate']
    engine=ROOT/'results/arena-openings-v1/reference/assets/stockfish14'
    env=scorer_env(ROOT,Path(sys.executable))
    env.update(FOW_PRIOR_MODEL=str(ROOT/plan['frozenExperiment']/'model'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    answers=[]
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        with ZipFile(source) as archive:
            for name in archive.namelist():
                if name.startswith('native-white/') or name=='bin/brain':archive.extract(name,directory)
        route=directory/'bin/brain'
        route.chmod(0o755)
        subprocess.run(['c++','-std=c++17','-O3','-pthread',directory/'native-white/brain.cpp',
                        '-o',route.with_name('brain-white')],check=True)
        for case in plan['diagnosticCases']:
            options=SimpleNamespace(brain=str(route),engine=str(engine),seed=case['seed'],rounds=0)
            with patch.dict(os.environ,env):
                worker=Worker(options,'candidate',case['side'][0])
            try:
                for i,t in enumerate(case['turns'],1):
                    end=time.monotonic()+t['bank']-.5
                    worker.send(wire(i,'-',t['forced'],t['bank'],end,t['views']))
                    row=worker.read(end)
                    assert row and (t['forced']=='-' or row['choice']==t['forced'])
                assert row['choice'] in case['legal'] and row['combinedBelief'] and row['tacticalEnabled']
                assert row['refineBudget']<=.25 and (not row['refinePasses'] or row['sightDirected']>0)
                answers.append(dict(game=case['game'],side=case['side'],ply=case['ply'],
                    **{k:row[k] for k in ('choice','sightDirected','refineBudget','refinePasses','refineChanged')}))
            finally:worker.close()
    with dest.open('x') as f:
        json.dump(dict(candidate=digest,casePlan=str(inputs.relative_to(ROOT)),host='Mac source diagnostic',rows=answers),f,indent=2)
        f.write('\n')
    for side in ('white','black'):
        trials=[r for r in answers if r['side']==side]
        print(side, len(trials),sum(r['refinePasses']>0 for r in trials),sum(r['refineChanged'] for r in trials))


if __name__=='__main__':
    with compute_slot('Mac source diagnostic of the symmetric sighting worker'):main()
