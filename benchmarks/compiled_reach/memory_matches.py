"""Fresh equal-clock candidate/parent/release games after memory qualification."""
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
from benchmarks.compiled_reach.memory_growth import ARCHIVE
from benchmarks.compiled_reach.memory_game_audit import audit
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.compiled_reach.quick_matches_v4 import activation as parent_activation
from benchmarks.live_belief import matches,study as live
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_validation import contracts
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read,save,sha,unpack


def activation(rows,arm):
    result=parent_activation(rows,'release' if arm=='release' else 'growth')
    for row in rows:
        enabled=bool((row.get('memoryGrowth') or {}).get('enabled'))
        assert enabled==(arm=='memory')
        if arm!='release': assert row['preExpansionCheckpoint']['enabled']
        if enabled:
            info=row['memoryGrowth']
            assert info['nodeCeiling'] is None
            assert info['rssLimitBytes']==2*1024**3 and info['virtualLimitBytes']==6*1024**3
            assert info['rssReserveBytes']==256*1024**2 and info['virtualReserveBytes']==512*1024**2
    return result


def build(plan,out):
    qualification=read(ROOT/plan['qualification']);assert qualification['passed']
    archive=ROOT/plan['candidateArchive']
    assert sha(archive)==qualification['package']['sha256']
    unpack(archive,out/'memory/package',sha(archive))
    shutil.copyfile(archive,out/ARCHIVE)
    return dict(archive=sha(out/ARCHIVE))


def game(plan,index):
    standard=contracts.command_for;out=ROOT/plan['output']
    def command(root,spec,manifest,seed,log):
        if spec.get('useAnytimeParent'):
            return [str(ROOT/plan['python']),'-I','-S','-B',str(out/'parent/package/launch.py'),
                    '--seed',str(seed),'--metrics',str(log)]
        return standard(root,spec,manifest,seed,log)
    with patch.object(contracts,'command_for',command),patch.object(live,'strict_audit',audit), \
         patch.object(roster,'closed_audit',live.audited_result),patch.object(prior,'activation',activation):
        prior.game(plan,index)
    spec=plan['games'][index]
    if spec['opponent']=='parent':
        folder=out/'memory'/spec['id']/'game'
        assert read(folder/'opponent.launch.json')['candidate']==plan['labels']['parent']
        save(folder/'opponent-activation.json',activation(prior.metrics(folder/'opponent.jsonl'),'parent'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--game',type=int)
    args=p.parse_args();plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'memory',ARCHIVE,build,summarize)
    else:game(plan,args.game)
