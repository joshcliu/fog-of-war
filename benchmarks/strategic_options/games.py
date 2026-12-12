"""Measure the planned first move and the move actually played on the subsequent turn."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.strategic_options.build import ARCHIVE, build
from benchmarks.strategic_options.policy import safe_menu
from benchmarks.submission_composition.study import read


def activation(rows,arm):
    counts=Counter()
    pending=None
    for row in rows:
        assert ('strategicOption' in row)==(arm=='option')
        if arm!='option': continue
        report=row['strategicOption']
        assert report['reason'] not in ('option integrity error','late or illegal option'),report
        assert row['move']==report['move']
        if report['reason']=='used followup':
            assert pending==(row['ply']-2) and report['mass']>0
        pending=row['ply'] if report['reason']=='changed' else None
        if report['native']!=report['move']:
            assert row['move'] in safe_menu(dict(row,move=report['native']))
            assert report['reason'] in ('changed','used followup') and report['seconds']<.26
            counts['first' if report['reason']=='changed' else 'second']+=1
        counts[report['reason']]+=1
    return dict(counts)


def summarize(plan,rows):
    cells=defaultdict(dict)
    first=second=both=0
    events=Counter()
    for row in rows:
        if row['stage']!='population':continue
        a,o=row['arm'],row['opponent']
        cells[a,o][row['seed'],row['color']]=row['score']
        if a=='option':
            r=read(ROOT/plan['output']/a/row['id']/'game/activation.json')
            events.update(r)
            f,s=r.get('first',0)>0,r.get('second',0)>0
            first+=f;second+=s;both+=f and s
    assert len(cells)==5
    for cell in cells.values():
        assert len(cell)==24 and all((seed,'white') in cell and (seed,'black') in cell for seed,_ in cell)
    scores={'/'.join(k):sum(v.values()) for k,v in cells.items()}
    opponents=('auxiliary','misty-opening')
    assert all(cells['option',o].keys()==cells['release',o].keys() for o in opponents)
    passed=(both>=4 and scores['option/frozen']>=15 and all(scores['option/'+o]>=12 for o in opponents)
            and sum(scores['option/'+o]-scores['release/'+o] for o in opponents)>=0)
    return dict(pointsOutOf24=scores,firstChangedGames=first,secondChangedGames=second,
                bothChangedGames=both,events=dict(events),qualified=passed)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--game',type=int)
    args=parser.parse_args()
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
    plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'option',ARCHIVE,build,lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster,'closed_audit',audited_result),patch.object(prior,'activation',activation):
            prior.game(plan,args.game)
