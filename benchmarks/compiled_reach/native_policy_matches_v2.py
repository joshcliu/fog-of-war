"""Fresh matches with the qualified publication-order repair on both parents."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
if __name__ == '__main__':
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
from benchmarks.compiled_reach import native_policy_matches as prior
from benchmarks.live_belief import matches
from benchmarks.submission_composition.study import read, sha, unpack

ARCHIVE = 'fogitos-anytime-native-policy-128-rc2.zip'
original_activation = prior.activation


def activation(rows, arm):
    result = original_activation(rows,arm)
    assert all(bool((row.get('preExpansionCheckpoint') or {}).get('enabled')) == (arm != 'release')
               for row in rows)
    return result


def build(plan, out):
    qualification = read(ROOT/plan['qualification'])
    assert qualification['passed']
    for arm,key in (('native','candidateArchive'),('growth',None)):
        archive = ROOT/(plan[key] if key else plan['archives']['parent'])
        assert sha(archive) == qualification['packages'][arm]['sha256']
    archive = ROOT/plan['candidateArchive']
    unpack(archive,out/'native/package',sha(archive))
    shutil.copyfile(archive,out/ARCHIVE)
    return dict(archive=sha(out/ARCHIVE))


def game(plan,index):
    with patch.object(prior,'activation',activation):
        prior.game(plan,index)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--game',type=int); args = parser.parse_args(); plan = read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'native',ARCHIVE,build,prior.summarize)
    else:
        game(plan,args.game)
