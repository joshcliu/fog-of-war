"""Qualification and real games for the private plan evaluator with exact quiet-leaf shortcuts."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.package import index
from benchmarks.strategic_options.build import ARCHIVE,compose
from benchmarks.strategic_options.fast import compile_fast,qualify
from benchmarks.strategic_options.games import activation,summarize
from benchmarks.submission_composition.study import read,save,sha,unpack


def build(plan,out):
    prior_pkg=ROOT/plan['referencePackage']
    reference=prior_pkg/'options.so'
    assert sha(reference)==plan['expectedLibrary']
    flags=['c++','-O3','-std=c++17','-shared','-fPIC']
    fast=compile_fast(flags,out)
    report=qualify(plan,out,reference,fast)
    assert report['passed'],'Linux leaf timing or decision gate failed; see fast-qualification.json'
    archive=out/ARCHIVE
    digest=compose(plan,archive,fast)
    pkg=out/'option/package'
    unpack(archive,pkg,digest)
    original=read(prior_pkg/'package-manifest.json')['files']
    with ZipFile(archive) as z:
        now=index(z)['files']
    assert original.keys()==now.keys() and {n for n in now if now[n]!=original[n]}=={'options.so'}
    assert sha(pkg/'options.so')==sha(fast)
    spec=importlib.util.spec_from_file_location('packaged_options',pkg/'option_policy.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    player=module.Player(module.Options(pkg/'options.so',pkg/'options-odds.json',pkg/'options-head.json'))
    fx=read(ROOT/plan['fixture'])
    first=player.choose(fx['row'],None,[fx['view']],monotonic()+.25)
    assert first['reason']=='changed' and first['move']==fx['chosen'] and player.pending
    pending=player.pending
    for prior_move,views,expected in [(None,fx['nextViews'],'expired'),(first['move'],['?'*64]*2,'unseen observation'),
                                     (first['move'],fx['nextViews'],'used followup')]:
        player.pending=pending
        got=player.choose(fx['nextGuard'],prior_move,views,monotonic()+.25)
        assert got['reason']==expected and player.pending is None
        if expected=='used followup':assert got['move']==fx['nextMove']
    records={}
    for mode,folder in [('frozen',out/'release/package'),('off',pkg),('enabled',pkg)]:
        trace=out/(mode+'-wire.jsonl')
        with patch.dict(os.environ,{'FOGITOS_OPTIONS_OFF':'1' if mode=='off' else '0'}):
            wire(ROOT/plan['python'],folder,trace,plan['wireSeed'])
        row,=map(json.loads,trace.read_text().splitlines())
        assert ('strategicOption' in row)==(mode=='enabled')
        records[mode]={k:row[k] for k in ('move','source','roots','digest')}
    assert records['frozen']==records['off']==records['enabled']
    result=dict(archive=digest,native=sha(fast),reference=sha(reference),wire=records,
                checkedBranches=report['conditionalBranches'],fixture=first,secondMove=fx['nextMove'])
    save(out/'qualification.json',result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--game',type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'option',ARCHIVE,build,lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster,'closed_audit',audited_result),patch.object(prior,'activation',activation):
            prior.game(plan,args.game)
