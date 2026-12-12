"""Matched-clock RC1 games gated on whole-package and child-fidelity qualification."""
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
from benchmarks.compiled_reach import memory_matches
from benchmarks.compiled_reach.fast_material_matches import activation as rc4_activation
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.compiled_reach.selective_children import ARCHIVE
from benchmarks.live_belief import matches
from benchmarks.submission_composition.study import read,sha,unpack


def activation(rows, arm):
    counts=rc4_activation(rows,'release' if arm=='release' else 'memory')
    previous=0
    for row in rows:
        info=row.get('selectiveChildren')
        assert bool(info)==(arm=='memory')
        if info:
            assert info['enabled'] and info['lifetimeQueries']>=previous
            assert info['lifetimeShort']<=info['lifetimeQueries']
            previous=info['lifetimeQueries']
    if arm=='memory':
        counts.update(selectiveQueries=previous,tailScores=rows[-1]['selectiveChildren']['lifetimeFilled'],
                      shortReplies=rows[-1]['selectiveChildren']['lifetimeShort'])
    return counts


def build(plan,out):
    qualification=read(ROOT/plan['qualification'])
    assert qualification['qualified'] and all(qualification['gates'].values())
    archive=ROOT/plan['candidateArchive']
    assert sha(archive)==qualification['package']['sha256']
    unpack(archive,out/'memory/package',sha(archive))
    shutil.copyfile(archive,out/ARCHIVE)
    return dict(archive=sha(archive))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);p.add_argument('--game',type=int)
    args=p.parse_args();plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'memory',ARCHIVE,build,summarize)
    else:
        with patch.object(memory_matches,'activation',activation):
            memory_matches.game(plan,args.game)
