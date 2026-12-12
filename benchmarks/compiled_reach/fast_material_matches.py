"""Fresh games of qualified bounded initialization with memory-only growth."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
if __name__=='__main__':
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
from benchmarks.compiled_reach import memory_matches as previous
from benchmarks.compiled_reach.fast_material import ARCHIVE
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.live_belief import matches
from benchmarks.submission_composition.study import read,save,sha,unpack

previous_activation=previous.activation
def activation(rows,arm):
    result=previous_activation(rows,arm)
    for row in rows:
        assert bool(row.get('fastMaterial'))==(arm!='release')
        info=row.get('boundedBootstrap')
        assert bool(info)==(arm!='release')
        if info:
            assert info['enabled'] and info['remainingFraction']==.5
            assert row['bootstrapBlueprint']['enabled']
            assert 0<=row['bootstrapBlueprint']['cancelled']<=1
            if row['iterations']>0:assert info['roots']==len(row['roots'])
            assert 0<=info['material']<=info['roots']<=128
            assert 0<=info['cancelled']<=1
            for key in ('material','evaluated','cancelled'):
                result['bootstrap'+key]=result.get('bootstrap'+key,0)+info[key]
    return result

def build(plan,out):
    qualification=read(ROOT/plan['qualification']);assert qualification['passed']
    archive=ROOT/plan['candidateArchive']
    assert sha(archive)==qualification['package']['sha256']
    assert sha(ROOT/plan['archives']['parent'])==qualification['parent']['sha256']
    unpack(archive,out/'memory/package',sha(archive));shutil.copyfile(archive,out/ARCHIVE)
    return dict(archive=sha(out/ARCHIVE))

def game(plan,index):
    with patch.object(previous,'activation',activation):previous.game(plan,index)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--game',type=int)
    args=p.parse_args();plan=read(args.plan)
    if args.game is None:matches.run(plan,args.plan.resolve(),'memory',ARCHIVE,build,summarize)
    else:game(plan,args.game)
