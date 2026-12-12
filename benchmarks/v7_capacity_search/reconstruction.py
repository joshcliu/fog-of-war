"""Compare locked rankers by replaying private observations from the initial board."""
import gzip
import json
import math
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from history import ROOT, OLD, Net, number, network, row_features, candidates, private_history, chess, referee, np
from train import load, save
from hashlib import sha256


def board_key(board):
    return board.fen(en_passant='fen', promoted=True)


def initialize(plan):
    global old, learned, width
    import torch
    torch.set_num_threads(1)
    old = Net(load(OLD))
    locked = torch.load(ROOT / plan['model'], map_location='cpu', weights_only=True)
    width = locked['width']
    learned = network(width,old).eval()
    learned.load_state_dict(locked['state'])


def logits(board, moves, history, start, end, mode):
    if len(moves) == 1 or mode == 'uniform':
        return np.zeros(len(moves))
    x = np.asarray([row_features(board,m,history,start,min(end,start+5)) for m in moves],dtype='f')
    if mode == 'old':
        return old.scores(x[:, :old.w.shape[0]])
    import torch
    with torch.inference_mode():
        return learned(torch.from_numpy(x[None]),torch.ones((1,len(x)),dtype=torch.bool))[0].numpy()


def decode(history, own_moves, observer, mode, tie_seed, limit):
    start = referee.FowBoard()
    assert referee.observation(start,observer)==history.views[0]
    frontier = {board_key(start):(start,0.)}
    end = len(history.views)-1
    for ply in range(end):
        children = {}
        for board, path_score in frontier.values():
            if board.turn == observer:
                move = own_moves[ply]
                if move not in referee.fow_moves(board):continue
                child = board.copy(stack=False);child.push(move)
                if referee.observation(child,observer)!=history.views[ply+1]:continue
                branches=[(child,path_score)]
            else:
                moves = candidates(board,history,ply,observer)
                if not moves:continue
                z = logits(board,moves,history,ply,end,mode)
                lp = z-np.logaddexp.reduce(z)
                branches=[]
                for m,score in zip(moves,lp,strict=True):
                    child=board.copy(stack=False);child.push(m)
                    branches.append((child,path_score+float(score)))
            for child,score in branches:
                key=board_key(child)
                if key in children:score=float(np.logaddexp(score,children[key][1]))
                children[key]=(child,score)
        if len(children)>limit:
            order=sorted(children,key=lambda k:(-children[k][1],number(f'{tie_seed}|{k}')))[:limit]
            children={key:children[key] for key in order}
        frontier=children
    return frontier


def case(entry):
    g, split, family, limit = entry
    end=6
    observer=bool(number(g['key'])%2)
    if split=='teams':
        observer=(g['players']['black']['name'] in ('duck','TUM'))
    own={i:chess.Move.from_uci(g['moves'][i]) for i in range(end) if (i%2==0)==observer}
    history=private_history(g['frames'],observer,end)
    candidates_by_mode={m:decode(history,own,observer,m,number(g['key']),limit) for m in ('uniform','old','new')}
    truth=referee.FowBoard()
    for uci in g['moves'][:end]:truth.push_uci(uci)
    key=board_key(truth)
    return dict(key=g['key'],split=split,family=family,observer='white' if observer else 'black',
                modes={m:dict(covered=key in boards,nonempty=bool(boards),retained=len(boards))
                       for m,boards in candidates_by_mode.items()})


def main(p):
    for name,h in (p['hashes']|p['remoteHashes']).items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h,name
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    save(out/'protocol.json',p)
    roster=load(ROOT/p['roster'])
    chosen={}
    for shard in p['datasets']:
        with gzip.open(ROOT/shard,'rt') as f:
            for g in map(json.loads,f):
                split, family=roster.get(g['key'],(None,None))
                if split not in ('openings','teams') or len(g['moves'])<7:continue
                slot=(split,family)
                rank=number(f"{p['seed']}|{g['key']}")
                if slot not in chosen or chosen[slot][0]>rank:
                    chosen[slot]=(rank,dict(key=g['key'],players=g['players'],frames=g['frames'][:7],moves=g['moves'][:6]))
    work=[]
    for split in ('openings','teams'):
        ordered=sorted((f for s,f in chosen if s==split),key=lambda f:number(f"{p['seed']}|{f}"))[:p['familiesPerPanel']]
        assert len(ordered)==p['familiesPerPanel']
        work.extend((chosen[split,f][1],split,f,p['width']) for f in ordered)
    save(out/'locked-roster.json',[(g['key'],s,f) for g,s,f,_ in work])
    with ProcessPoolExecutor(max_workers=min(12,len(os.sched_getaffinity(0))),initializer=initialize,initargs=(p,)) as pool:
        rows=list(pool.map(case,work,chunksize=2))
    save(out/'cases.json',rows)
    result={}
    for split in ('openings','teams'):
        cases=[r['modes'] for r in rows if r['split']==split]
        delta=np.asarray([int(r['new']['covered'])-int(r['old']['covered']) for r in cases])
        rng=np.random.default_rng(p['seed'])
        ci=np.quantile(rng.choice(delta,(10000,len(delta))).mean(1),[.025,.975]).tolist()
        result[split]=dict(n=len(cases),exactBoardCounts={m:sum(r[m]['covered'] for r in cases) for m in ('uniform','old','new')},
                          newOnly=int(sum(delta==1)),oldOnly=int(sum(delta==-1)),delta95=ci,
                          empty={m:sum(not r[m]['nonempty'] for r in cases) for m in ('uniform','old','new')})
    save(out/'result.json',result);print(result,flush=True)

if __name__=='__main__':main(load(sys.argv[1]))
