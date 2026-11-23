"""Matched private-policy self-play and observation-conditioned short replays."""
from collections import Counter
from dataclasses import dataclass
import random
import time
import chess
import numpy as np
from benchmarks.v6_simulated_belief.data import Sightings, canonical, ENEMY
from research.private_rollouts import PrivateInput
from referee import FowBoard, observation, position_key, outcome

EYE = np.eye(7,dtype=np.float32)


def placement(board, side):
    result = np.zeros(64,np.uint8)
    for sq,piece in board.piece_map().items():
        if piece.color != side:
            result[sq if side else sq^56] = piece.piece_type
    return result


def decide(private, rng, greed):
    moves = private.legal()
    if rng.random() > greed:
        return rng.choice(moves)
    def value(action):
        m=chess.Move.from_uci(action)
        target=private.view[m.to_square].lower()
        reward={'p':1,'n':3,'b':3,'r':5,'q':9,'k':100}.get(target,0)
        center=3.5-abs(chess.square_file(m.to_square)-3.5)
        return reward*2 + (6 if m.promotion else 0) + .18*center + rng.random()*2
    return max(moves,key=value)


@dataclass
class Frame:
    board: object
    private: tuple
    incoming: str
    key: tuple
    x: object = None


def initial():
    board=FowBoard()
    private=tuple(PrivateInput(s,observation(board,s),None,
                  chess.BB_CORNERS & (chess.BB_RANK_1 if s else chess.BB_RANK_8),None,0)
                  for s in (False,True))
    return Frame(board,private,'',position_key(board))


def advance(frame,action):
    board=frame.board.copy(stack=False)
    board.push(board.parse_uci(action))
    private=tuple(p.after(observation(board,p.side),action if p.side==frame.board.turn else None)
                  for p in frame.private)
    return Frame(board,private,action,position_key(board))


def play(opening,rng,limit):
    styles=(rng.choice((.50,.90)),rng.choice((.50,.90)))
    histories=(Sightings(),Sightings())
    frames=[initial()]
    counts=Counter({frames[0].key:1})
    for t in range(limit):
        f=frames[-1]
        if outcome(f.board,counts):
            break
        side=f.board.turn
        for s in (False,True):
            histories[s].observe(f.private[s].view,t,s)
        f.x=histories[side].pack(t)
        move=opening[t] if t<len(opening) else decide(f.private[side],rng,styles[side])
        histories[side].own_move(move,side)
        frames.append(advance(f,move))
        counts[frames[-1].key]+=1
    return frames,styles


def ordinary_rows(frames):
    return [(f.x,EYE[placement(f.board,f.board.turn)]) for t,f in enumerate(frames)
            if t>=8 and t%4<2 and f.x is not None]


def fork(frames,styles,t,span,rng,plan,stats):
    side=frames[t].board.turn
    start=t-span
    counts=Counter(f.key for f in frames[:start+1])
    accepted=[]
    previous=set()
    for _ in range(plan["attempts"]):
        stats["attempts"]+=1
        f=frames[start]
        reps=counts.copy()
        for i in range(start+1,t+1):
            actor=f.board.turn
            if actor==side:
                move=frames[i].incoming
                if move not in f.private[side].legal():
                    break
            else:
                move=decide(f.private[actor],rng,styles[actor])
            prior=f.key
            f=advance(f,move)
            stats["transitions"]+=1
            reps[f.key]+=1
            if f.private[side].view!=frames[i].private[side].view or outcome(f.board,reps):
                break
        else:
            previous.add(prior)
            accepted.append(placement(f.board,side))
    stats["acceptedPaths"]+=len(accepted)
    if len(accepted)<plan["minAccepted"] or len({a.tobytes() for a in accepted})<2:
        return None
    stats["multiAnchorAtPenultimate"]+=int(len(previous)>1)
    return frames[t].x,EYE[np.stack(accepted)].mean(0)


def generate(args):
    shard,plan,openings=args
    rng=random.Random(plan['seed']+1000*shard)
    start=time.process_time()
    parents=[play(rng.choice(openings),rng,plan['simulationMaxPly']) for _ in range(plan['commonGamesPerShard'])]
    common=[row for frames,_ in parents for row in ordinary_rows(frames)]
    cases=[(frames,styles,t) for frames,styles in parents for t in range(11,len(frames))
           if frames[t].x is not None and frames[t].private[frames[t].board.turn].view==
              frames[t-1].private[frames[t].board.turn].view]
    stats=dict(commonCpu=time.process_time()-start, commonGames=len(parents), commonRows=len(common), parentSilentCases=len(cases))
    if not cases:
        raise ValueError('no eligible private forks')
    results={}
    for arm in ('ordinary','fork'):
        rng=random.Random(plan['seed']+1000*shard+1+(arm=='fork'))
        rows=[]
        work=Counter()
        start=time.process_time()
        while time.process_time()-start<plan['cpuSecondsPerArmPerShard']:
            if arm=='ordinary':
                frames,_=play(rng.choice(openings),rng,plan['simulationMaxPly'])
                rows.extend(ordinary_rows(frames))
                work['games']+=1
                work['transitions']+=len(frames)-1
            else:
                if work['cases']%len(cases)==0:
                    rng.shuffle(cases)
                frames,styles,t=cases[work['cases']%len(cases)]
                row=fork(frames,styles,t,rng.choice((3,5)),rng,plan,work)
                work['cases']+=1
                if row is not None:
                    rows.append(row)
        stats[arm]=dict(work,cpu=time.process_time()-start,rows=len(rows))
        results[arm]=rows
    return common,results,stats
