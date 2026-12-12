"""Run Linux transfer qualification followed by matched games with both plan evaluators."""
import argparse
import importlib.util
import json
import os
from collections import defaultdict
from functools import partial
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.live_belief import matches
from benchmarks.misty_goal_roster import match as roster
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.strategic_options.games import activation
from benchmarks.strategic_options.history_plans import compile_model,root_weights,tracker,weighted_solver
from benchmarks.strategic_options.playing_history_build import ARCHIVE,compose
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.two_stage import check_game
from benchmarks.submission_composition.study import read,save,sha,unpack


def qualify_policy(package,fixture):
    # A controlled import path for the release module's private data/parameters.
    sys.path.insert(0,str(package))
    try:
        spec=importlib.util.spec_from_file_location('packaged_history_player',package/'playing_history.py')
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(package))
    results=[]
    for case in fixture:
        player=module.HistoryPlayer(package,case['side']=='white')
        # Earlier frames were consumed as they would have arrived during the game.
        for i,view in enumerate(case['views'][:-2]):
            player.instrument.observe(view)
            player.ply+=1
        started=monotonic()
        info=player.choose(case['row'],None,case['views'][-2:],started+.25)
        finished=monotonic()-started
        ok=info['reason'] in ('changed','ordinary preferred','no contrasting plans') and finished<=.26
        if ok:
            # Always compare a completed timed result to the same policy at fixed work.
            fixed=module.HistoryPlayer(package,case['side']=='white')
            ref=fixed.choose(case['row'],None,case['views'],monotonic()+8.)
            assert info['move']==ref['move'] and info['reason']==ref['reason']
            assert max((abs(v-ref['values'][k]) for k,v in (info.get('values') or {}).items()),default=0.)<1e-9
            assert case['referenceMove']==ref['move']
        results.append(dict(ply=case['row']['ply'],side=case['side'],reason=info['reason'],choice=info['move'],complete=ok,
                            seconds=finished,opening=case['opening'],baseMove=case['baseMove']))
    return results


def build(p,out):
    library=compile_model(out,True)
    archive=out/ARCHIVE
    digest=compose(ROOT/p['archives']['uniform'],archive,library)
    pack=out/'option/package';unpack(archive,pack,digest)
    private=qualify_policy(pack,read(ROOT/p['fixtures']))
    groups={r['opening'] for r in private if r['complete'] and r['baseMove']!=r['choice']}
    passed=sum(r['complete'] for r in private)>=.8*len(private) and len(groups)>=4
    save(out/'linux-private-transfer.json',dict(passed=passed,compared=len(private),changedOpenings=len(groups),decisions=private))
    assert passed,'Linux private transfer gate stopped the cohort'
    records={}
    for mode,folder in [('release',out/'release/package'),('off',pack),('on',pack)]:
        trace=out/(mode+'-wire.jsonl')
        with patch.dict(os.environ,{'FOGITOS_OPTIONS_OFF':'1' if mode=='off' else '0'}):
            wire(ROOT/p['python'],folder,trace,p['wireSeed'])
        row,=map(json.loads,trace.read_text().splitlines())
        assert ('strategicOption' in row)==(mode=='on')
        records[mode]={k:row[k] for k in ('move','source','roots','digest')}
    assert records['off']==records['on']==records['release']
    receipt=dict(archive=digest,native=sha(library),wire=records,changedOpenings=len(groups),transferGate=True)
    save(out/'qualification.json',receipt)
    return receipt


class HistoryReplay:
    def __init__(self,package,private_views,white):
        self.engine=Options(package/'options.so',package/'options-odds.json',package/'options-head.json')
        self.tracker=tracker(white)
        self.ply=-1
        self.views=private_views

    def decide(self,row,view,end):
        while self.ply<row['ply']:
            self.ply+=1;self.tracker.observe(self.views[self.ply])
        assert view==self.views[self.ply]
        w=root_weights(self.tracker,row['roots'])
        return weighted_solver(self.engine,w).decide(row,view,end)


def validate(package,arm,replay,streams,game,specs,clock):
    if arm=='option':
        views=[f[game['color']] for f in replay['frames']]
        engine=HistoryReplay(package,views,game['color']=='white')
        for row in streams[0]:assert row['strategicOption']['historyPly']==row['ply']
    elif arm=='uniform':
        engine=Options(package/'options.so',package/'options-odds.json',package/'options-head.json')
        assert all('historyPly' not in r['strategicOption'] for r in streams[0])
    else:engine=None
    return check_game(engine,replay,streams,dict(game,arm='option' if arm=='uniform' else arm),specs,clock)


def summarize(p,rows):
    cells=defaultdict(dict)
    active=0
    for r in rows:
        if r['stage']!='population':continue
        cells[r['arm'],r['opponent']][r['seed'],r['color']]=r['score']
        if r['arm']=='option':
            a=read(ROOT/p['output']/'option'/r['id']/'game/activation.json')
            active+=bool(a.get('first',0) and a.get('second',0))
    assert len(cells)==6 and all(len(v)==24 for v in cells.values())
    for a,o in cells:assert all((s,'black') in cells[a,o] and (s,'white') in cells[a,o] for s,_ in cells[a,o])
    points={'/'.join(k):sum(v.values()) for k,v in cells.items()}
    for o in ('frozen','auxiliary','misty-opening'):
        assert cells['option',o].keys()==cells['uniform' if o=='frozen' else 'release',o].keys()
    hist=('auxiliary','misty-opening')
    passed=(active>=4 and points['option/frozen']>=max(15,points['uniform/frozen']) and all(points['option/'+o]>=12 for o in hist)
            and sum(points['option/'+o]-points['release/'+o] for o in hist)>=0)
    return dict(pointsOutOf24=points,bothChangedGames=active,qualified=passed)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--game',type=int)
    args=parser.parse_args();p=read(args.plan)
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
    if args.game is None:
        matches.run(p,args.plan.resolve(),'option',ARCHIVE,build,lambda rows:summarize(p,rows))
    else:
        arm=p['games'][args.game]['arm']
        audit=partial(validate,ROOT/p['output']/arm/'package',arm)
        with patch.object(roster,'closed_audit',audit),patch.object(prior,'activation',lambda rows,who:activation(rows,'option' if who=='uniform' else who)):
            prior.game(p,args.game)
