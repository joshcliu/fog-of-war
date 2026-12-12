"""Source-level activation probe on macOS. Each row uses only one player's real observation history."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import history
from benchmarks.v6_tactical_sampler.verify_release import scorer_env
from benchmarks.v8_sighting_preparation import package
from benchmarks.v8_timing_allocation import build


def main(output):
    if sys.platform!='darwin' or output.exists():
        raise ValueError('Requires macOS and unused output')
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        build.native(dest)
        root=package.ROOT
        engine=root/'results/arena-openings-v1/reference/assets/stockfish14'
        options=SimpleNamespace(brain=str(dest/'brain'),engine=str(engine),rounds=0,seed=440884001)
        env=scorer_env(root,Path(sys.executable))|package.FLAGS
        env['FOW_PRIOR_MODEL']=str(root/'results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model')
        rows=[]
        for policy in build.POLICIES:
            for side in ('white','black'):
                with patch.dict(os.environ,env|{'FOGITOS_V8_ALLOCATION':policy}):
                    worker=Worker(options,'candidate',side[:1])
                try:
                    for n,((actual,views,legal),bank) in enumerate(zip(history(side=='white'),(180,90,35)),1):
                        end=time.monotonic()+12
                        worker.send(wire(n,actual,'-',bank,end,views))
                        r=worker.read(end)
                        assert r['choice'] in legal and r['nativeMove']==r['choice'] and r['budgetPolicy']==policy
                        assert r['combinedBelief'] and r['tacticalEnabled'] and 'sightCalls' in r
                        current,future=r['extraCurrentSeconds'],r['extraNextSeconds']
                        assert abs(current+future-max(0.,min(1.,(bank-r['beliefSeconds']-45.)/105.)))<.001
                        assert policy!='current' or future==0
                        assert policy!='next' or current==0
                        if bank==35:assert not r['nightEligible'] and current==future==0
                        rows.append(dict(side=side,bank=bank,policy=policy,move=r['choice'],
                            current=current,next=future,wallAfterChoice=r['afterSearchSeconds'],searchSeconds=r['searchSeconds'],
                            prepared=r['priorPrepared'],matched=r['matchedPrepared']))
                finally:
                    worker.close()
        with output.open('x') as f:
            json.dump(dict(sourceOnly=True,source=package.BRAIN,turns=rows),f,indent=2);f.write('\n')
        print('Verified',len(rows),'private-view clock allocations')


if __name__=='__main__':
    with compute_slot('Source qualification of v8 timing schedules'):
        main(package.ROOT/'results/local-v8-timing-allocation-2026-11-24-v1.json')
