"""Reweight compatible next boards using only modeled opponent and actual private views."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/local-hidden-reply-filter-2026-11-14-v1.json"
SYMBOLS=" pnbrqk"


def exposed(board):
    king=board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn,king)


def targets(board, white, hidden, actions):
    categories=[]
    for square in hidden:
        pc=board.piece_at(square)
        categories.append(pc.piece_type if pc and pc.color!=white else 0)
    risk=[]
    for action in actions:
        board.push(action)
        risk.append(int(exposed(board)))
        board.pop()
    return np.eye(7)[categories],np.array(risk,dtype=float)


def predict(query, model):
    start=time.perf_counter()
    white=query["side"]=="white"
    own=chess.Move.from_uci(query["own"])
    actions=list(map(chess.Move.from_uci,query["nextLegal"]))
    hidden=[i for i,c in enumerate(query["nextView"]) if c=="?"]
    assert hidden and actions
    numerator=np.zeros((2,len(hidden),7))
    risk=np.zeros((2,len(actions)))
    mass=np.zeros(2)
    paths=[]
    calls=0
    roots=sorted(set(query["roots"]),key=lambda s:hashlib.sha256(("fogitos-hidden-reply-01:"+s).encode()).digest())[:8]
    for fen in roots:
        board=FowBoard(fen)
        assert board.turn==white and observation(board,white)==query["startView"] and own in fow_moves(board)
        board.push(own)
        if exposed(board) or observation(board,white)!=query["postOwnView"]:
            continue
        moves=fow_moves(board)
        if not moves:
            continue
        keys=[m.uci() for m in moves]
        # Compute this only on roots that have a surviving transition, but evaluate the prior on
        # the original unfiltered opponent menu. Normalize once, after conditioning on the observation.
        probs=None
        for move in moves:
            board.push(move)
            if not exposed(board) and observation(board,white)==query["nextView"] and set(fow_moves(board))==set(actions):
                if probs is None:
                    board.pop()
                    probs=model.probabilities(observation(board,not white),keys,not white,query["ply"]+1)
                    assert set(probs)==set(keys) and abs(sum(probs.values())-1)<1e-5
                    assert all(0<=a<=1 for a in probs.values())
                    calls+=1
                    board.push(move)
                a=1./len(moves)
                weights=np.array([a,.5*(a+probs[move.uci()])])/len(roots)
                placement,danger=targets(board,white,hidden,actions)
                numerator+=weights[:,None,None]*placement
                risk+=weights[:,None]*danger
                mass+=weights
                paths.append(["".join(str(i) for i in placement.argmax(axis=1)),move.uci(),weights.tolist()])
            board.pop()
    if paths:
        numerator/=mass[:,None,None]
        risk/=mass[:,None]
        assert np.max(np.abs(numerator.sum(axis=2)-1))<1e-7
    else:
        numerator.fill(1/7)
        risk.fill(.5)
    return dict(placement=numerator.tolist(),risk=risk.tolist(),paths=paths,hidden=hidden,
                actions=query["nextLegal"],worlds=len(roots),modelCalls=calls,
                matchedTransitions=len(paths),seconds=time.perf_counter()-start)


def seal(plan, out, games):
    model=RolloutOpponent(ROOT/plan["model"])
    assert sha(ROOT/plan["model"])==plan["modelSha"]
    skipped=Counter()
    sealed=[]
    for g in games:
        assert sha(ROOT/g["telemetry"])==g["telemetrySha256"] and sha(ROOT/g["replay"])==g["replaySha256"]
        side=g["side"]
        white=side=="white"
        schedule=[i+int(not white) for i in (24,48,72)]
        stream=Stream(side)
        frames=read(ROOT/g["replay"])["frames"]
        rows={r["ply"]:r for r in map(json.loads,(ROOT/g["telemetry"]).read_text().splitlines())}
        private={}
        for i,frame in enumerate(frames[:-1]):
            if i>max(schedule)+2:
                break
            feature=stream.observe(frame[side],frame["clocks"][int(not white)])
            if feature is not None:
                row=rows[i]
                assert row["move"] in feature["legal"]
                private[i]=feature
                stream.record(row["move"])
        for ply in schedule:
            if ply+2 not in private:
                skipped["game ended before next decision"]+=1
                continue
            row=rows[ply]
            nxt=rows[ply+2]
            if any(r["source"]!="search" or r["error"] is not None for r in (row,nxt)):
                skipped["emergency or search error"]+=1
                continue
            if not row["roots"]:
                skipped["no previous search roots"]+=1
                continue
            q=dict(side=side,ply=ply,own=row["move"],roots=row["roots"],startView=private[ply]["view"],
                   postOwnView=frames[ply+1][side],nextView=private[ply+2]["view"],nextLegal=private[ply+2]["legal"])
            # The prediction interface receives no replay, hidden move, next chosen move, or referee board.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",RuntimeWarning)
                pred=predict(q,model)
            sealed.append(dict(game=g["id"],family=g["connectedGroup"],ply=ply,**pred))
    save(out/"predictions.json",sealed)
    save(out/"selection.json",dict(games=[g["id"] for g in games],skipped=skipped,queries=len(sealed)))


def score(plan,out,games):
    predictions=read(out/"predictions.json")
    by_game={g["id"]:g for g in games}
    scores=[]
    for row in predictions:
        g=by_game[row["game"]]
        frames=read(ROOT/g["replay"])["frames"]
        i=row["ply"]+2
        b=FowBoard()
        for f in frames[1:i+1]:
            b.push_uci(f["move"])
        assert observation(b,b.turn)==frames[i][g["side"]] and sorted(m.uci() for m in fow_moves(b))==row["actions"]
        assert row["hidden"]==[s for s,c in enumerate(frames[i][g["side"]]) if c=="?"]
        assert not exposed(b)
        label,risk=targets(b,b.turn,row["hidden"],list(map(chess.Move.from_uci,row["actions"])))
        occupied=label[:,0]==0
        errors=((np.asarray(row["placement"])-label)**2).sum(axis=2)
        danger=(np.asarray(row["risk"])-risk)**2
        picked=row["actions"].index(frames[i+1]["move"])
        actual="".join(str(n) for n in label.argmax(axis=1))
        path_weights=np.array([w for code,move,w in row["paths"] if code==actual])
        represented=bool(path_weights.size)
        scores.append(dict(game=row["game"],family=row["family"],ply=row["ply"],supported=bool(row["paths"]),
             hiddenPlacementSupported=represented,worlds=row["worlds"],calls=row["modelCalls"],seconds=row["seconds"],
             all=errors.mean(axis=1).tolist(),occupied=errors[:,occupied].mean(axis=1).tolist() if occupied.any() else None,
             empty=errors[:,~occupied].mean(axis=1).tolist() if (~occupied).any() else None,
             danger=danger.mean(axis=1).tolist(),chosenDanger=danger[:,picked].tolist(),
             played=row["actions"][picked],actuallyFatal=bool(risk[picked]),beforeAndAfterRisk=np.array(row["risk"])[:,picked].tolist()))
    families=sorted({r["family"] for r in scores})
    metrics={}
    for key in ("all","occupied","empty","danger","chosenDanger"):
        values=[]
        for family in families:
            subset=[r[key] for r in scores if r["family"]==family and r[key] is not None]
            if subset:
                values.append(np.mean(subset,axis=0))
        controls,weighted=np.array(values).T
        differences=controls-weighted
        rng=np.random.default_rng(220121117)
        ci=np.quantile(rng.choice(differences,size=(5000,len(differences))).mean(axis=1),[.025,.975])
        metrics[key]=dict(uniform=float(controls.mean()),weighted=float(weighted.mean()),gain=float(differences.mean()),
                          paired95=ci.tolist(),families=len(values))
    support=[r for r in scores if r["supported"]]
    enough=len(support)>=36 and len({r["family"] for r in support})>=18
    main=metrics["all"]
    passed=bool(enough and main["gain"]>=.02*main["uniform"] and main["paired95"][0]>0 and
                min(metrics[k]["gain"] for k in ("occupied","danger"))>=0)
    costs=[r["seconds"] for r in scores]
    summary=dict(games=len(games),queries=len(scores),families=len(families),supported=len(support),
        supportFamilies=len({r["family"] for r in support}),truePlacements=sum(r["hiddenPlacementSupported"] for r in scores),
        elapsedMedianP95=np.quantile(costs,[.5,.95]).tolist(),calls=sum(r["calls"] for r in scores),
        metrics=metrics,passed=passed,protocolSha=sha(PLAN),predictionSha=sha(out/"predictions.json"),codeSha=sha(Path(__file__)))
    save(out/"scores.json",scores)
    save(out/"result.json",summary)
    print(json.dumps(summary),flush=True)


if __name__=="__main__":
    with compute_slot("one-observation hidden reply filter on archived private roots"):
        cfg=read(PLAN)
        gs=[g for g in read(ROOT/cfg["inventory"]) if g["role"]=="development"]
        assert len(gs)==72 and all(g["format"]=="candidate" for g in gs)
        dest=ROOT/cfg["output"]
        dest.mkdir(exist_ok=False)
        seal(cfg,dest,gs)
        score(cfg,dest,gs)
