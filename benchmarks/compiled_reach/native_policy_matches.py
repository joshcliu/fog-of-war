"""Matched-budget games of immutable native-policy, parent, and v5 packages."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
if __name__ == '__main__':
    os.environ.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
from benchmarks.compiled_reach import quick_matches_v4 as prior_audit
from benchmarks.compiled_reach.native_policy import ARCHIVE
from benchmarks.live_belief import matches, study as live
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_validation import contracts
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read, save, sha, unpack


def activation(rows, arm):
    assert arm in ('native', 'parent', 'release')
    result = prior_audit.activation(rows, 'release' if arm == 'release' else 'growth')
    for row in rows:
        assert bool((row.get('nativePolicyCommit') or {}).get('enabled')) == (arm == 'native')
        if arm == 'native':
            assert row['guards'] == []
            if row['iterations'] > 0:
                assert row['anytimeSearch']['checkedKind'] == 'king_checked_policy'
                assert row['kingGuard']['completed']
    return result


def build(plan, out):
    qualification = read(ROOT/plan['qualification'])
    assert qualification['passed']
    archive = ROOT/plan['candidateArchive']
    assert sha(archive) == qualification['package']['sha256']
    unpack(archive, out/'native/package', sha(archive))
    shutil.copyfile(archive, out/ARCHIVE)
    return dict(archive=sha(out/ARCHIVE))


def summarize(games):
    cells = {}
    for g in games:
        if g['stage'] != 'population':
            continue
        cell = cells.setdefault(g['opponent'], {})
        key = g['seed'], g['color']
        assert key not in cell
        cell[key] = g['score']
    assert set(cells) == {'parent', 'frozen'}
    result = {}
    for op, cell in cells.items():
        seeds = {s for s,c in cell}
        assert len(cell) == 24 and len(seeds) == 12
        assert all((s,c) in cell for s in seeds for c in ('white','black'))
        result[op] = dict(points=sum(cell.values()), wins=sum(x==1 for x in cell.values()),
            draws=sum(x==.5 for x in cell.values()), losses=sum(x==0 for x in cell.values()),
            pairedScore=interval({s:(cell[s,'white']+cell[s,'black'])/2 for s in seeds}))
    return dict(cells=result, eligibleForFurtherTesting=all(c['points'] >= 15 for c in result.values()), promotion=False)


def game(plan, index):
    standard = contracts.command_for
    out = ROOT/plan['output']
    def command(root, spec, manifest, seed, log):
        if spec.get('useAnytimeParent'):
            return [str(ROOT/plan['python']),'-I','-S','-B',str(out/'parent/package/launch.py'),
                    '--seed',str(seed),'--metrics',str(log)]
        return standard(root,spec,manifest,seed,log)
    with patch.object(contracts,'command_for',command), \
         patch.object(live,'strict_audit',prior_audit.audit), \
         patch.object(roster,'closed_audit',live.audited_result), \
         patch.object(prior,'activation',activation):
        prior.game(plan,index)
    spec = plan['games'][index]
    folder = out/'native'/spec['id']/'game'
    if spec['opponent'] == 'parent':
        assert read(folder/'opponent.launch.json')['candidate'] == plan['labels']['parent']
        save(folder/'opponent-activation.json',activation(prior.metrics(folder/'opponent.jsonl'),'parent'))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path)
    parser.add_argument('--game',type=int)
    args=parser.parse_args();plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'native',ARCHIVE,build,summarize)
    else:
        game(plan,args.game)
