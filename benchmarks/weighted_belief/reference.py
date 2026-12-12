"""Independent breadth-first reference using the official Python referee.

This intentionally shares neither native rule code nor the native work queue.
"""
from collections import defaultdict
import math
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key


def canonical(board, clocks=True):
    b=board.copy(stack=False)
    if not any(b.generate_pseudo_legal_ep()):b.ep_square=None
    b.promoted=0;b.fullmove_number=1
    if not clocks:b.halfmove_clock=0
    return b.fen(en_passant='fen')


def encode(reps):return ''.join(f'{k}#{v}|' for k,v in sorted(reps.items()))


def decode(text):
    return {k:int(v) for entry in text.split('|') if entry for k,v in [entry.rsplit('#',1)]}


def probabilities(board, menu, model, odds, head):
    if not model:return [1/len(menu)]*len(menu)
    view=observation(board,board.turn)
    view=view if board.turn else ''.join(view[i^56].swapcase() for i in range(64))
    flip=0 if board.turn else 56
    alphabet='PNBRQKpnbrqk?-#';scores=[]
    for move in menu:
        src,dst=move.from_square^flip,move.to_square^flip
        kind='PNBRQK'.index(view[src]);score=math.log(odds[src+64*dst])
        for anchor,center in enumerate((src,dst)):
            for j in range(9):
                x,y=center%8+j%3-1,center//8+j//3-1
                token=view[8*y+x] if 0<=x<8 and 0<=y<8 else '#'
                score+=head[((2*kind+anchor)*9+j)*15+alphabet.index(token)]
        scores.append(score)
    raw=[math.exp(v-max(scores)) for v in scores];den=math.fsum(raw)
    return [.95*v/den+.05/len(menu) for v in raw]


def alive(board,reps):
    # Translate the independently maintained repetition representation to the referee.
    count=defaultdict(int)
    for fen,n in reps.items():count[position_key(FowBoard(fen))]=n
    return outcome(board,count) is None


def initial(fen,repetition=''):
    b=FowBoard(fen);reps=decode(repetition) if repetition else {canonical(b,False):1}
    return {(canonical(b),encode(reps)):1.}


def step(table,event,side,model,odds,head):
    out=defaultdict(float)
    for (fen,reptext),mass in table.items():
        board=FowBoard(fen);reps=decode(reptext);ours=board.turn==side
        if ours!=bool(event['own']) or not alive(board,reps):continue
        menu=sorted(fow_moves(board),key=lambda m:m.uci())
        if ours:
            menu=[m for m in menu if m.uci()==event['own']];probs=[1.]*len(menu)
        else:probs=probabilities(board,menu,model,odds,head)
        for move,p in zip(menu,probs):
            child=board.copy(stack=False);child.push(move);history=dict(reps)
            if child.halfmove_clock==0 or child.clean_castling_rights()!=board.clean_castling_rights():history={}
            key=canonical(child,False);history[key]=history.get(key,0)+1
            if observation(child,side)!=event['view']:continue
            if event['continued'] and not alive(child,history):continue
            out[canonical(child),encode(history)]+=mass*p
    return dict(out)


def compare(actual,expected,tolerance=1e-10):
    assert actual.keys()==expected.keys(), ('support',len(actual),len(expected),list(actual.keys()-expected.keys())[:1],list(expected.keys()-actual.keys())[:1])
    a,b=math.fsum(actual.values()),math.fsum(expected.values())
    assert abs(a-b)<=tolerance*max(abs(b),1e-300),('total',a,b)
    error=max((abs(actual[k]/a-v/b) for k,v in expected.items()),default=0.) if b else 0.
    assert error<tolerance,('probabilities',error)
    return dict(states=len(actual),mass=a,maxNormalizedError=error)
