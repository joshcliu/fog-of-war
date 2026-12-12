"""Play sealed candidate moves to the horizon with two private players on sampled worlds."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import copy
import hashlib
import json
from pathlib import Path
import random
import sys
import time
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import History,Returns

def seed(*key):
    return int.from_bytes(hashlib.sha256(json.dumps(key).encode()).digest()[:8],'little')


def load_actor(white,history):
    actor=History(white)
    for i,v in enumerate(history['observations']):
        actor.observe(v)
        move=history['ownMoves'].get(str(i))
        if move:
            actor.tracker.record_move(chess.Move.from_uci(move))
    return actor


def play(fen,actor,move,opponent,rng,prior,model):
    b=FowBoard(fen)
    us=b.turn
    assert us==actor.white and observation(b,us)==actor.tracker.current
    own=copy.deepcopy(actor)
    other=History(not us)
    # The hypothetical opponent knows its own castling entitlement. Its past
    # sightings are unknown; cold start is a modeled assumption.
    other.tracker.rights=int(b.clean_castling_rights()) & int(b.occupied_co[not us])
    other.ply=own.ply-1
    other.observe(observation(b,not us))
    actors={us:own,not us:other}
    reps=Counter({position_key(b):1})
    assert outcome(b,reps) is None
    values={}
    for length in range(1,97):
        white=b.turn
        current=actors[white]
        menu=current.tracker.legal_moves()
        assert set(menu)==set(fow_moves(b))
        if length==1:
            chosen=chess.Move.from_uci(move)
        else:
            context=current.menu(menu,prior)
            if white==us or opponent=='factored':
                chosen=menu[model.choices(context)['factored']]
            else:
                # Couple random draws across candidate actions, even when the
                # number of available moves and resulting trajectories differ.
                probs=np.exp(context.prior.astype(np.float64))
                k=np.searchsorted(np.cumsum(probs),rng.random()*probs.sum(),side='right')
                chosen=menu[min(int(k),len(menu)-1)]
        assert chosen in menu
        current.tracker.record_move(chosen)
        b.push(chosen)
        reps[position_key(b)]+=1
        end=outcome(b,reps)
        if end is not None:
            score=.5 if end[0]=='1/2-1/2' else float((end[0]=='1-0')==us)
            for horizon in (1,8,96):
                values.setdefault(horizon,score)
            return values,length,True
        for color,a in actors.items():
            a.observe(observation(b,color))
        if length in (1,8,96):
            state=prior.states(own.view,own.memory[:64],b.turn==us,own.ply)
            values[length]=.5+.5*float(prior.values(state)[0])
    return values,96,False


def score_case(args):
    cfg,case,record=args
    p=read(ROOT/cfg['privateModel'])
    prior=Player(ROOT/p['base']);model=Returns(ROOT/p['output']/'returns.json')
    ref=ROOT/cfg['reference']
    rpc=ref/'cases'/case['id']/str(record['seed'])/'private-rpc.jsonl'
    stream=[json.loads(line) for line in rpc.open()]
    assert [x['direction'] for x in stream[:4]]==['input','output','input','output']
    hello,_,history,restored=[r['value'] for r in stream[:4]]
    white=hello['side']=='white'
    actor=load_actor(white,history)
    assert restored['complete'] and restored['observation']==actor.tracker.current
    assert actor.ply==case['ply'] and record['move']==case['policy']['native']
    actions=sorted({record['move'],case['policy']['one']})
    available={m.uci() for m in actor.tracker.legal_moves()}
    assert set(actions)<=available and available==set(restored['legal'])
    world_indices=random.Random(seed(cfg['seed'],case['id'])).sample(range(len(record['roots'])),min(8,len(record['roots'])))
    assert world_indices
    started=time.monotonic()
    totals={m:{t:[] for t in (1,8,96)} for m in actions}
    paths=[]
    for draw,i in enumerate(world_indices):
        fen=record['roots'][i]
        for other in ('factored','stochastic'):
            for m in actions:
                result,length,finished=play(fen,actor,m,other,random.Random(seed(cfg['seed'],case['id'],draw,other)),prior,model)
                paths.append(dict(draw=draw,opponent=other,action=m,plies=length,terminal=finished,points=result))
                for h,y in result.items():
                    totals[m][h].append(y)
    averages={m:{str(h):float(np.mean(v)) for h,v in results.items()} for m,results in totals.items()}
    selected={k:min(actions,key=lambda m:(-averages[m][k],m!=record['move'],m)) for k in ('1','8','96')}
    return dict(id=case['id'],actor=hello['side'],ply=actor.ply,native=record['move'],prior=case['policy']['one'],
                rpcSha256=sha(rpc),samples=world_indices,scores=averages,picks=selected,paths=paths,seconds=time.monotonic()-started)


def main(path):
    p=read(path);out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    save(out/'protocol.json',p)
    base=read(ROOT/p['historyStudy']);records=read(ROOT/p['reference']/'choices.json')
    actor_cfg=read(ROOT/p['privateModel'])
    files=[path,Path(__file__),ROOT/p['reference']/'choices.json',ROOT/p['reference']/'independent-query-audit.json',
           ROOT/p['historyStudy'],ROOT/p['privateModel'],ROOT/actor_cfg['base'],ROOT/actor_cfg['output']/'returns.json',
           ROOT/'research/private_action_returns.py',ROOT/'research/full_menu_player.py',ROOT/'vendor/mit-starter/referee.py']
    save(out/'pins.json',{str(f.relative_to(ROOT)):sha(f) for f in files})
    # This process has no need to load any terminal comparison outcomes.
    cases=[(p,{k:c[k] for k in ('id','ply','policy')},records[c['id']][0]) for c in base['cases'].values()]
    assert len(cases)==60
    with ProcessPoolExecutor(max_workers=4) as pool:
        for case in pool.map(score_case,cases,chunksize=1):
            save(out/'cases'/(case['id']+'.json'),case)
    sealed={c['id']:sha(out/'cases'/(c['id']+'.json')) for c in base['cases'].values()}
    save(out/'seal.json',sealed);print('Sealed',len(sealed),'origins',flush=True)


if __name__=='__main__':
    with compute_slot('roll out two private players on sampled belief worlds'):
        main(Path(sys.argv[1]).resolve())
