"""Within-position revealed preference for rook or queen offers with hidden tactical support."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import referee
from benchmarks.rc1_hidden_style.study import OUT as STYLE, load_game
from benchmarks.submission_composition.study import read,save,sha

ID='local-rc1-offered-piece-2026-11-19-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def inspect_offer(b,move,view,repetitions):
    me=b.turn
    b.push(move)
    key=referee.position_key(b)
    repetitions[key]+=1
    try:
        if referee.outcome(b,repetitions) is not None or b.is_attacked_by(me,b.king(b.turn)):
            return None
        defenders=list(b.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[move.to_square]))
        if not defenders or not any(view[d.from_square]==b.piece_at(d.from_square).symbol() for d in defenders):
            return None
        for take in defenders:
            b.push(take)
            # The offered piece has gone. Any attacker still in place was stationary.
            # King capturable is the first course adjudication, before draw rules.
            recapture_loses=b.is_attacked_by(me,b.king(not me))
            b.pop()
            if not recapture_loses:
                return False
        return True
    finally:
        repetitions[key]-=1
        b.pop()


def play(job):
    domain,s=job
    path=ROOT/s['path']
    assert sha(path)==s['fileHash']
    g=load_game(path)
    frames=g['frames']
    b=referee.FowBoard()
    reps=Counter({referee.position_key(b):1})
    counts=Counter()
    rows=[]
    for ply,(f,n) in enumerate(zip(frames,frames[1:])):
        action=b.parse_uci(n['move'])
        actor=ply%2
        if s['actors'][actor] is not None:
            counts['turns']+=1
            if b.piece_type_at(action.from_square) in (chess.ROOK,chess.QUEEN):
                counts['majorMoves']+=1
                side='black' if actor else 'white'
                view=f[side]
                placed=inspect_offer(b,action,view,reps)
                if placed is not None:
                    counts['offers']+=1
                    counts['playedTraps']+=int(placed)
                    victim=b.piece_type_at(action.to_square)
                    offers={action.uci():placed}
                    companions=list(b.generate_pseudo_legal_moves(from_mask=chess.BB_SQUARES[action.from_square]))
                    for alternative in companions:
                        if alternative==action or b.piece_type_at(alternative.to_square)!=victim:
                            continue
                        trap=inspect_offer(b,alternative,view,reps)
                        if trap is not None:
                            offers[alternative.uci()]=trap
                    if len(set(offers.values()))>1:
                        assert view==referee.observation(b,b.turn)
                        rows.append(dict(ply=ply,chosen=action.uci(),trap=placed,options=offers,
                                         enemyKingVisible=view[b.king(not b.turn)]!='?',
                                         share=sum(offers.values())/len(offers)))
        b.push(action)
        reps[referee.position_key(b)]+=1
    return dict(domain=domain,game=s['game'],group=s['group'],path=s['path'],sha256=s['fileHash'],counts=dict(counts),rows=rows)


def summarize(games):
    c=Counter()
    groups=defaultdict(list)
    mixed=[]
    for g in games:
        c.update(g['counts'])
        if g['rows']:
            groups[g['group']].append(np.mean([int(r['trap'])-r['share'] for r in g['rows']]))
            mixed.append(g)
    vals=np.array([np.mean(v) for v in groups.values()])
    result=dict(games=len(games),counts=dict(c),mixedGames=len(mixed),mixedGroups=len(vals),
                mixedTurns=sum(len(g['rows']) for g in mixed),chosenTraps=sum(r['trap'] for g in mixed for r in g['rows']))
    if len(vals):
        rng=np.random.default_rng(1798976301)
        boot=vals[rng.integers(len(vals),size=(4000,len(vals)))].mean(axis=1)
        result.update(gain=np.mean(vals).item(),interval=np.quantile(boot,[.025,.975]).tolist())
    result['advance']=len(mixed)>=20 and len(vals)>=12 and result.get('interval',[-1])[0]>0
    return result


if __name__=='__main__':
    OUT.mkdir(exist_ok=False)
    jobs=[(d,s) for d in ('public','linux') for s in read(STYLE/(d+'-inventory.json'))
          if s['split']=='test' and s['game']!='adaptive-1798733006-black-reserve']
    with ProcessPoolExecutor(max_workers=4) as pool:
        cases=list(pool.map(play,jobs,chunksize=6))
    save(OUT/'cases.json',cases)
    groups={d:summarize([s for s in cases if s['domain']==d]) for d in ('public','linux')}
    save(OUT/'summary.json',dict(groups=groups,advance=all(r['advance'] for r in groups.values()),
                                 protocol=sha(PLAN),code=sha(Path(__file__)),cases=sha(OUT/'cases.json')))
    print(groups)
