"""Fresh Linux cohort using the existing frozen fast archive and both commit-stage audits."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.live_belief import matches
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.strategic_options.build import ARCHIVE
from benchmarks.strategic_options.games import activation,summarize
from benchmarks.strategic_options.two_stage import checker
from benchmarks.submission_composition.study import read,save,sha,unpack


def build(p,out):
    original=ROOT/p['qualifiedStudy']
    assert read(original/'fast-qualification.json')['passed']
    q=read(original/'qualification.json')
    assert q['archive']==p['expectedArchive']==sha(original/ARCHIVE)
    target=out/ARCHIVE
    shutil.copyfile(original/ARCHIVE,target)
    unpack(target,out/'option/package',p['expectedArchive'])
    assert q['native']==sha(out/'option/package/options.so')
    save(out/'qualification.json',q)
    save(out/'fast-qualification.json',read(original/'fast-qualification.json'))
    return q


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--game',type=int)
    args=parser.parse_args()
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
    p=read(args.plan)
    if args.game is None:
        matches.run(p,args.plan.resolve(),'option',ARCHIVE,build,lambda rows:summarize(p,rows))
    else:
        with patch.object(roster,'closed_audit',checker(ROOT/p['output']/'option/package')),patch.object(prior,'activation',activation):
            prior.game(p,args.game)
