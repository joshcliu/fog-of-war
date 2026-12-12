"""Replicate the same fixed-work private prefix before comparing two terminal continuations on Mac."""
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, digest, write, scorer_env, compute_slot
from benchmarks.greek_gift_model import expert_choice_study as forks

def run(p, out):
    out.mkdir(exist_ok=False)
    base=ROOT/p['parent']
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      FOGITOS_ALIAS_ATTACK='0', OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    completed=[]
    for idx,s in enumerate(p['cases']):
        folder=out/str(idx);folder.mkdir()
        frames=json.load(gzip.open(ROOT/s['source'],'rt'))['frames']
        ply=s['ply']; branches={}; receipts=[]
        order=['native','alternative'];random.Random(p['orderSeed']+idx).shuffle(order)
        for arm in order:
            move=s[arm]
            case=dict(side=s['side'],ply=ply,prefix=frames[:ply+1],futureSeeds=[s['pairSeed']],
                      native=move,expert=move,postDecisionClocks=frames[ply+1]['clocks'])
            with ExitStack() as scope:
                game,seats,trace=forks.replay_private_prefix(p,case,base,p['rounds'],scope)
                write(folder/(arm+'-prefix.json'),trace)
                receipts.append(trace)
                if len(receipts)==2 and receipts[0]!=receipts[1]:
                    raise RuntimeError('independently reconstructed fixed-work search receipts differ')
                assert trace[-1]['choice']==s['native'], 'ordinary source failed to reproduce the selected native move'
                assert not forks.live.commit(game,{'move':move})
                assert game.frames[-1]['clocks']==case['postDecisionClocks']
                result=forks.live.play(game,seats)
                assert result is not None
                forks.live.log_game(folder,arm,game,result)
                forks.audit_frames(dict(frames=game.frames,**result),800)
                branches[arm]=result
                write(folder/(arm+'-outcome.json'),result)
                print(idx,arm,result,flush=True)
                if result['failedSide']: raise RuntimeError('Mac diagnostic forfeit; stop for review')
        completed.append(dict(index=idx,seat=s['side'],ply=ply,branches=branches))
    write(out/'result.json',{'kind':'selected fixed-work Mac continuations','games':completed})

if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    assert all(digest(ROOT/path)==sha for path,sha in p['pins'].items())
    with compute_slot(p['id']):
        run(p,ROOT/p['output'])
