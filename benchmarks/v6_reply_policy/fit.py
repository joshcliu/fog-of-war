"""Fit v6's reply distribution from its private observation and legal move menu."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot

VALUES = dict(zip("pnbrqk", (1,3,3,5,9,12)))
KINDS = "pnbrqk"
BASE = ["mover_"+c for c in KINDS]+["victim_"+c for c in KINDS]+["promotion","victimMinusMover"]
EXTRA = ["castle","advance","centralize","visibleKingDanger","moveIntoAttack","escapeAttack","defendedArrival",
         "endangeredMaterial","savedMaterial","nearKing","development","freshTarget","repeatPiece","recaptureSquare"]


def private_features(view, before, last, side, menu):
    visible = chess.BaseBoard(None)
    for square, symbol in enumerate(view):
        if symbol not in "?-":
            visible.set_piece_at(square, chess.Piece.from_symbol(symbol))
    king = visible.king(side)
    result = []
    for m in menu:
        a,b = m.from_square,m.to_square
        mover, victim = view[a].lower(), view[b].lower()
        assert mover in KINDS and victim != "?"
        capture = victim in KINDS
        if mover=="p" and a%8!=b%8 and not capture:
            capture,victim=True,"p"
        castle = mover=="k" and abs(b-a)==2
        child=visible.copy()
        child.remove_piece_at(a)
        if mover=="p" and capture and view[b]=="-":
            child.remove_piece_at(b-8 if side else b+8)
        child.set_piece_at(b,chess.Piece(m.promotion or KINDS.index(mover)+1,side))
        if castle:
            rook_from,rook_to=(a+3,a+1) if b>a else (a-4,a-1)
            child.remove_piece_at(rook_from)
            child.set_piece_at(rook_to,chess.Piece(chess.ROOK,side))
        danger=child.is_attacked_by(not side,b)
        was=visible.is_attacked_by(not side,a)
        guarded=child.is_attacked_by(side,b)
        normalized_a,normalized_b=(a,b) if side else (a^56,b^56)
        dist=lambda sq: abs(3.5-sq%8)+abs(3.5-sq//8)
        value=VALUES[mover]/9.
        feat=[mover==k for k in KINDS]+[victim==k for k in KINDS]
        feat += [bool(m.promotion), (VALUES[victim]/9.-value) if capture else 0.]
        feat += [castle,(normalized_b//8-normalized_a//8)/7.,(dist(a)-dist(b))/7.,
                 child.is_attacked_by(not side,b if mover=="k" else king),danger,was and not danger,guarded,
                 value*danger*(not guarded),value*was*(not danger),chess.square_distance(b,king)/7.,
                 normalized_a//8==0 and mover in "nb",capture and before[b]!=view[b],
                 last is not None and a==last.to_square,last is not None and b==last.to_square]
        result.append(feat)
    return np.array(result,dtype=np.float32)


def extract(entry):
    folder=ROOT/entry["folder"]
    path=folder/"replay.json.gz"
    assert hashlib.sha256(path.read_bytes()).hexdigest()==entry["sha"]
    receipt_path=folder/"receipt.json"
    assert hashlib.sha256(receipt_path.read_bytes()).hexdigest()==entry["receipt"]
    seat_no=int(entry["seat"]=="black")
    command=json.loads(receipt_path.read_bytes())["commands"][seat_no]
    assert command[command.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
    assert command[command.index("--role")+1]=="candidate" and command[command.index("--rounds")+1]=="0"
    g=json.loads(gzip.decompress(path.read_bytes()))
    seat=entry["seat"];side=seat=="white";before=None;last=None
    frames=g["frames"]
    opening=" ".join(f["move"] for f in frames[1:7])
    board=referee.FowBoard()
    rows=[]
    for i,after in enumerate(frames[1:]):
        observed=board.parse_uci(after["move"])
        if board.turn==side:
            view=frames[i][seat]
            menu=sorted(referee.fow_moves(board),key=lambda a:a.uci())
            assert view==referee.observation(board,side)
            x=private_features(view,before or view,last,side,menu)
            risk=[]
            for m in menu:
                board.push(m)
                risk.append(bool(board.king(not side) is not None and board.is_attacked_by(not side,board.king(side))))
                board.pop()
            rows.append((x,menu.index(observed),risk))
            last=observed
        board.push(observed)
        if board.turn!=side:
            before=after[seat]
    return entry["seed"],opening,rows


def arrays(groups):
    rows=[r for _,_,g in groups for r in g]
    starts=np.cumsum([0]+[len(x) for x,_,_ in rows[:-1]])
    sizes=np.array([len(x) for x,_,_ in rows])
    labels=starts+np.array([i for _,i,_ in rows])
    x=np.concatenate([r[0] for r in rows])
    risk=np.concatenate([r[2] for r in rows])
    seed=np.array([s for s,_,g in groups for _ in g])
    return x,starts,sizes,labels,risk,seed


def probabilities(x,w,start,sizes):
    z=x@w
    mass=np.exp(z-np.repeat(np.maximum.reduceat(z,start),sizes))
    return mass/np.repeat(np.add.reduceat(mass,start),sizes)


def train(data,cols):
    x,start,sizes,labels,_,_=data
    x=np.ascontiguousarray(x[:,:cols])
    w=np.zeros(cols,dtype=np.float32)
    first=np.zeros_like(w);second=np.zeros_like(w)
    for epoch in range(1,151):
        probs=probabilities(x,w,start,sizes)
        probs[labels]-=1
        grad=(probs@x)/len(labels)+.001*w
        first=.9*first+.1*grad
        second=.999*second+.001*grad*grad
        w-=.04*(first/(1-.9**epoch))/(np.sqrt(second/(1-.999**epoch))+1.e-7)
    return w


def score(data,base,full):
    x,starts,sizes,labels,risk,seeds=data
    uncertain=np.logical_xor(np.maximum.reduceat(risk,starts),np.minimum.reduceat(risk,starts))
    result={};arrays_by_model={}
    for name,w in (("uniform",np.zeros_like(base)),("simple",base),("private",full)):
        q=probabilities(np.ascontiguousarray(x[:,:len(w)]),w,starts,sizes)
        loss=-np.log(q[labels])
        danger=np.add.reduceat(q*risk,starts)
        brier=(danger-risk[labels])**2
        result[name]=dict(logLoss=float(loss.mean()),criticalBrier=float(brier[uncertain].mean()),
                          actualExposure=float(risk[labels][uncertain].mean()),forecastExposure=float(danger[uncertain].mean()))
        arrays_by_model[name]=loss,brier
    diff=arrays_by_model["simple"][1]-arrays_by_model["private"][1]
    sums=[];counts=[]
    for seed in np.unique(seeds):
        selected=uncertain & (seeds==seed)
        sums.append(diff[selected].sum());counts.append(selected.sum())
    draws=np.random.default_rng(91713).integers(len(sums),size=(5000,len(sums)))
    den=np.array(counts)[draws].sum(axis=1)
    ci=np.quantile(np.array(sums)[draws].sum(axis=1)[den>0]/den[den>0],[.025,.975])
    return dict(moves=len(labels),critical=int(uncertain.sum()),actualCriticalExposures=int(risk[labels][uncertain].sum()),
                seeds=len(sums),models=result,brierGain=float(diff[uncertain].mean()),paired95=ci.tolist())


def main(path):
    plan=json.loads(path.read_bytes())
    out=ROOT/plan["output"]
    with compute_slot("Fit and audit the private v6 response policy"):
        out.mkdir(exist_ok=False)
        groups=defaultdict(list)
        with ProcessPoolExecutor(max_workers=plan["workers"]) as pool:
            for entry,game in zip(plan["inputs"],pool.map(extract,plan["inputs"],chunksize=2)):
                groups[entry["panel"]].append(game)
        train_data=arrays(groups["fit"])
        base=train(train_data,len(BASE));full=train(train_data,len(BASE)+len(EXTRA))
        model=dict(simple=base.tolist(),private=full.tolist(),features=BASE+EXTRA)
        (out/"model.json").write_text(json.dumps(model,indent=2)+"\n")
        seen={o for _,o,_ in groups["fit"]}
        result={}
        for label in ("development","heldout"):
            games=[g for g in groups[label] if g[1] not in seen]
            result[label]=dict(games=len(games),sharedOpeningExclusions=len(groups[label])-len(games),**score(arrays(games),base,full))
            seen.update(o for _,o,_ in groups[label])
        result["fitGames"]=len(groups["fit"]);result["fitMoves"]=len(train_data[3])
        result["qualifies"]=all(r["actualCriticalExposures"]>=15 and r["brierGain"]>=.005 and r["paired95"][0]>0
                                and r["models"]["private"]["logLoss"]<r["models"]["simple"]["logLoss"]
                                for r in [result["development"],result["heldout"]])
        result["protocolHash"]=hashlib.sha256(path.read_bytes()).hexdigest()
        (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result))


if __name__=="__main__":
    main(Path(sys.argv[1]))

