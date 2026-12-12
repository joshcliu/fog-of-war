"""Fit an opponent response head that can be evaluated once per private information set."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.fit import games
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/private-context-opponent-2026-11-16-v1.json"
ALPHABET="PNBRQKpnbrqk?-#"
DIM=6*2*9*len(ALPHABET)
PLACES=18


@lru_cache(maxsize=64)
def neighborhood(square):
    x,y=square%8,square//8
    return [8*(y+dy)+x+dx if 0<=x+dx<8 and 0<=y+dy<8 else None
            for dy in (-1,0,1) for dx in (-1,0,1)]


def encode(view, white, menu):
    flip=0 if white else 56
    board=view if white else "".join(view[i^flip].swapcase() for i in range(64))
    result=np.empty((len(menu),PLACES),dtype=np.int32)
    keys=np.empty(len(menu),dtype=np.int32)
    for i,m in enumerate(menu):
        src=m.from_square^flip; dst=m.to_square^flip
        mover="PNBRQK".index(board[src]); keys[i]=src+64*dst
        for anchor,center in enumerate((src,dst)):
            base=(2*mover+anchor)*9
            for j,square in enumerate(neighborhood(center)):
                token=board[square] if square is not None else "#"
                result[i,anchor*9+j]=(base+j)*len(ALPHABET)+ALPHABET.index(token)
    return keys,result


def design(records):
    features=[];keys=[];chosen=[];lengths=[];gids=[];total=0
    for i,record in enumerate(records):
        folder=ROOT/"results"/record["study"]/record["id"]/"game"
        assert sha(folder/"replay.json")==record["replaySha256"] and (folder/"audit.json").is_file()
        replay=read(folder/"replay.json")
        color=not games(record["study"])[record["id"]]["white"]
        side="white" if color else "black"
        ev=[e for e in replay["protocol"]["events"] if e["side"]==side]
        views=[e["text"] for e in ev if e["direction"]=="input" and len(e["text"])==64]
        moves=[e["text"][5:] for e in ev if e["direction"]=="output" and e["text"].startswith("move ")]
        turns=list(range(int(not color),len(replay["frames"])-1,2))
        assert views==[f[side] for f in replay["frames"][:turns[-1]+1]]
        assert moves==[replay["frames"][ply+1]["move"] for ply in turns]
        tracker=ObservationTracker(color)
        for ply,view in enumerate(views):
            tracker.observe(view)
            if (ply%2==0)!=color:continue
            move=chess.Move.from_uci(moves[ply//2])
            menu=sorted(tracker.legal_moves(),key=lambda m:m.uci())
            assert move in menu
            if ply>=8:
                k,x=encode(view,color,menu)
                keys.append(k);features.append(x)
                chosen.append(total+menu.index(move));total+=len(menu);lengths.append(len(menu));gids.append(i)
            tracker.record_move(move)
    indices=np.concatenate(features).ravel()
    matrix=csr_matrix((np.ones(len(indices)),indices,np.arange(0,len(indices)+1,PLACES)),shape=(total,DIM))
    lengths=np.array(lengths)
    return matrix,np.concatenate(keys),np.r_[0,lengths.cumsum()[:-1]],lengths,np.array(chosen),np.array(gids)


def distribution(logits,starts,lengths):
    m=np.repeat(np.maximum.reduceat(logits,starts),lengths)
    raw=np.exp(logits-m)
    return raw/np.repeat(np.add.reduceat(raw,starts),lengths)


def main():
    plan=read(PLAN);out=ROOT/plan["output"];out.mkdir(exist_ok=False)
    families=read(ROOT/plan["families"])
    for field in ("seed","opening"):
        assert not {r[field] for r in families["train"]}&{r[field] for r in families["test"]}
    odds=np.log(np.array(read(ROOT/plan["parent"])))
    x,keys,starts,lengths,chosen,_=design(families["train"])
    offset=odds[keys]
    def objective(w):
        p=distribution(offset+x@w,starts,lengths)
        cost=-np.log(p[chosen]).sum()+2*w@w
        p[chosen]-=1
        return cost,x.T@p+4*w
    fit=minimize(objective,np.zeros(DIM),method="L-BFGS-B",jac=True,options={"maxiter":100})
    assert np.isfinite(fit.x).all() and (fit.success or fit.nit==100)
    save(out/"head.json",dict(weights=fit.x.tolist(),alphabet=ALPHABET,baseline=sha(ROOT/plan["parent"])))
    x,keys,starts,lengths,chosen,gids=design(families["test"])
    base=distribution(odds[keys],starts,lengths)
    contextual=distribution(odds[keys]+x@fit.x,starts,lengths)
    def loss(p):
        probs=.95*p+.05/np.repeat(lengths,lengths)
        np.testing.assert_allclose(np.add.reduceat(probs,starts),1)
        return -np.log(probs[chosen])
    loss0,loss1=loss(base),loss(contextual)
    groups=defaultdict(list)
    for i,record in enumerate(families["test"]):
        idx=gids==i
        groups[record["opponent"]].append((float(loss0[idx].mean()),float(loss1[idx].mean())))
    scores={k:np.mean(v,axis=0).tolist() for k,v in groups.items()}
    registered=read((ROOT/plan["parent"]).parent/"review.json")
    assert all(np.isclose(pair[0],registered["scoresUniformThenLearned"][k][1]) for k,pair in scores.items())
    # Two distinct referee boards have exactly the same private opening view and legal menu for White.
    from referee import FowBoard, observation, fow_moves
    initial=FowBoard()
    hidden=FowBoard();hidden.remove_piece_at(chess.A7);hidden.set_piece_at(chess.A6,chess.Piece(chess.PAWN,False))
    assert initial.board_fen()!=hidden.board_fen()
    views=[observation(b,True) for b in (initial,hidden)]
    menus=[sorted(fow_moves(b),key=lambda m:m.uci()) for b in (initial,hidden)]
    assert views[0]==views[1] and menus[0]==menus[1]
    a,b=[encode(v,True,m) for v,m in zip(views,menus)]
    assert all(np.array_equal(s,t) for s,t in zip(a,b))
    gain=float(np.mean([a-b for a,b in scores.values()]))
    save(out/"review.json",dict(passed=all(a>b for a,b in scores.values()) and gain>=.2,
         trainGames=len(families["train"]),testGames=len(families["test"]),heldOutMoves=len(starts),
         gameBalancedLogLoss=scores,meanGain=gain,fitIterations=fit.nit,hiddenBoardInvariance=True,
         artifact=sha(out/"head.json"),source=sha(Path(__file__)),plan=sha(PLAN)))
    print(scores,gain)


if __name__=="__main__":
    with compute_slot("fit a portable private-observation head for the native opponent"):
        main()
