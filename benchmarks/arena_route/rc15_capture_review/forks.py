"""Fork each private worker at the first review that recommends a different move."""
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import random

HERE=Path(__file__).resolve().parent
ROOT=Path('/mnt/md0/jcliu/fow-arena-route')
LEGACY=ROOT/'runs/rc13-clock-risk-live-forks-20261130-v1/legacy'
sys.path.insert(0,str(LEGACY))
import fork_lab as fork

P=json.loads((HERE/'protocol.json').read_text())
ENEMY='v10-rc19'
CAND='v11-rc15'
BUILD=HERE.with_name(HERE.name+'-build')
fork.HERE=HERE


def build():
    release=HERE/'release'
    release.mkdir()
    for name,source in ((CAND,BUILD/CAND),(ENEMY,ROOT/'release'/ENEMY)):
        (release/name).symlink_to(source, target_is_directory=True)
        fork.ARENA=HERE
        pkg=fork.build(name)
        if name==CAND:
            p=pkg/'launch.py'
            p.write_text(fork.controller.replace(p.read_text(),'"FOW_CAPTURE_REVIEW": "2"','"FOW_CAPTURE_REVIEW": "1"'))
        parent=ROOT/'runs/rc13-castling-leaf-repair-20261130-v1'
        # The first three moves are a deterministic fixed-work parity fixture.
        reports=[json.loads(subprocess.check_output([sys.executable,'-B',parent/'parity.py',x,parent/'parity'],text=True))
                 for x in (source,pkg)]
        if reports[0]!=reports[1]: raise ValueError(('Snapshot parity',name))
    return dict(passed=True)


def play(pair,color,fixture,dest):
    seed=P['seed']+pair
    side=int(color=='black')
    with ExitStack() as scope:
        seats=[fork.seat(CAND if i==side else ENEMY,c,seed+P['opponentSeedOffset']*(i!=side),
                         4 if fixture else 0,scope) for i,c in enumerate(fork.family.COLORS)]
        game=fork.family.Game()
        unserved=None
        reviewed=0
        eligible=0
        while True:
            terminal=fork.family.referee.outcome(game.board,game.repetitions)
            result=dict(result=terminal[0],reason=terminal[1],failedSide=None) if terminal else None
            if result is None and len(game.trace)>=1000:
                result=dict(result='1/2-1/2',reason='Move limit reached',failedSide=None)
            if result is None:
                mover=game.seat
                row,result=fork.family.decide(game,seats)
            if result is None:
                is_candidate=mover==side and row.get('decisionSource')=='search'
                if is_candidate:
                    eligible+=int('captureReviewComplete' in row)
                    reviewed+=int(bool(row.get('captureReviewComplete')))
                trigger=is_candidate and row.get('captureReviewAlternative') is not None
                if trigger and (row.get('captureReviewOrdinary')!=row['move'] or not row.get('captureReviewComplete')):
                    raise ValueError('Proposal disagrees with charged private search')
                if (fixture and mover==side and row['decision']==3) or (trigger and unserved is None):
                    if all(s.context is not None for s in seats):break
                    if fixture:raise ValueError('Unavailable twin snapshot')
                    unserved=len(game.trace)
                result=fork.family.commit(game,row)
            if result:
                if fixture:raise ValueError('Fixture terminated early')
                fork.family.log_game(dest,'shared',game,result)
                return dict(pair=pair,color=color,forked=False,eligible=eligible,reviewed=reviewed,unserved=unserved,
                            endings=dict.fromkeys(('stock','alternative'),result))
        moves={'stock':row['move'],'alternative':row['move'] if fixture else row['captureReviewAlternative']}
        if not fixture and len(set(moves.values()))!=2: raise ValueError('Identical alternative')
        clocks=game.clocks.copy();clocks[side]+=2
        clocks=[round(x,6) for x in clocks]
        fork.family.log_game(dest,'prefix',game,dict(result='*',reason='private proposal'))
        order=list(moves)
        random.Random(f'{seed}-{color}').shuffle(order)
        branches={}
        for arm in order:
            branches[arm]=fork.continuation(game,seats,row,moves[arm],clocks,2 if fixture else None)
            with gzip.open(dest/(arm+'.json.gz'),'xt') as f:json.dump(branches[arm],f,separators=(',',':'))
        stock,alt=branches['stock'],branches['alternative']
        if stock['signatures']!=alt['signatures'] or stock['clocks']!=alt['clocks']:raise ValueError('Fork provenance')
        if fixture and (stock['moves']!=alt['moves'] or stock['ending']!=alt['ending']):raise ValueError('Twin failure')
        return dict(pair=pair,color=color,forked=True,eligible=eligible,reviewed=reviewed,unserved=None,
                    moves=moves,clocks=clocks,order=order,ply=len(game.trace),audit={k:v for k,v in row.items()
                    if k.startswith('captureReview')},endings={a:b['ending'] for a,b in branches.items()})


if __name__=='__main__':
    thp=runpy.run_path(str(BUILD/CAND/'thp_policy.py'))['configure'](allow_unsupported=False)
    if not thp['disabled']:raise ValueError('THP policy')
    if sys.argv[1]=='build':
        result=build();out=HERE/'fork-build.json'
    else:
        dest=Path(sys.argv[4]);result=play(int(sys.argv[2]),sys.argv[3],sys.argv[1]=='fixture',dest);out=dest/'result.json'
    with out.open('x') as f: json.dump(result,f,allow_nan=False)
