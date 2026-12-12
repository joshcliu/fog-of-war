"""Compare both scores on the same live panels using private transcripts only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_sighting_depth.build import FLAG, ROOT


def probe(out, cases, engine, python, model):
    results = []
    for case in cases:
        env = dict(os.environ, FOGITOS_EXACT_BELIEF='1', FOGITOS_PRICE_SIGHTING='1',
                   FOGITOS_SIGHTING_DEPTH_AUDIT='1', FOW_TACTICAL32='tactical',
                   FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                   FOW_PRIOR_MODEL=str(model), FOW_PRIOR_PYTHON=str(python),
                   OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
        env[FLAG] = '1'
        cmd = [out/'brain','candidate',case['side'][0],str(case['seed']),engine,'0']
        # Forced prefixes construct the native four-round search used by the replay harness.
        # Send each deadline immediately before its turn so startup does not consume its allowance.
        with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            assert proc.stdout.readline().strip()==b'READY'
            for seq,turn in enumerate(case['turns'],1):
                packet=wire(seq,'-',turn['forced'],turn['bank'],time.monotonic()+turn['bank']-.5,turn['views'])
                proc.stdin.write(packet)
                proc.stdin.flush()
                row=json.loads(proc.stdout.readline())
                if turn['forced']!='-':
                    assert row['choice']==turn['forced']
            proc.stdin.close()
            assert proc.wait(timeout=15)==0
        assert row['choice'] in case['legal'] and row['combinedBelief'] and row['tacticalEnabled']
        assert 0 <= row['sightValuesChanged'] <= row['sightValuesRead']
        results.append(dict(game=case['game'],ply=case['ply'],side=case['side'],
                            **{k:row[k] for k in ('choice','sightValuesRead','sightValuesChanged',
                                                  'sightAdviceChanged','sightScoreChanged','sightPairs','sightDirected')}))
    result=dict(cases=results,affectedDecisions=sum(r['sightValuesChanged']>0 for r in results),
                changedAdviceDecisions=sum(r['sightAdviceChanged']>0 for r in results),
                changedScoreDecisions=sum(r['sightScoreChanged']>0 for r in results))
    (out/'private-diagnostics.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    import tempfile
    from benchmarks.compute_slot import compute_slot
    from benchmarks.v7_sighting_depth.build import build
    plan=json.loads(Path(sys.argv[1]).read_text())
    result_path=Path(sys.argv[2])
    if result_path.exists():
        raise FileExistsError(result_path)
    with tempfile.TemporaryDirectory() as tmp, compute_slot('local sighting depth diagnostic'):
        out=Path(tmp)
        receipt=build(plan,out)
        result=probe(out,plan['diagnosticCases'],ROOT/'results/arena-openings-v1/reference/assets/stockfish14',
                     Path(sys.executable),ROOT/plan['frozenExperiment']/'model')
        with result_path.open('x') as f:
            json.dump(dict(build=receipt,diagnostics=result),f,indent=2)
            f.write('\n')
