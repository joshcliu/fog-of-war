"""Seal private rerank proposals on native decisions, then audit immediate alternative outcomes."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets, weights
from benchmarks.submission_composition.study import read, save, sha
from research.private_move_filter import MoveFilter

PLAN=ROOT/"benchmarks/plans/native-exposure-evidence-2026-11-16-v1.json"


def propose(folder):
    p=read(PLAN)
    info=read(folder/"summary.json")
    assert info["mode"]=="native" and not info["failure"]
    side=info["color"];white=side=="white"
    tracker=ObservationTracker(white)
    est=MoveFilter(white,weights(ROOT/p["filter"]))
    logs={r["ply"]:r for r in (json.loads(s) for s in (folder/"candidate.jsonl").open())}
    # Explicitly project the stored wire data to one seat before inference.
    replay=read(folder/"replay.json")
    private=[(f[side],None if (i%2==0)!=white else replay["frames"][i+1]["move"])
             for i,f in enumerate(replay["frames"][:-1])]
    records=[]
    for ply,(view,move) in enumerate(private):
        tracker.observe(view);est.observe(view)
        if move is None:continue
        legal=sorted(tracker.legal_moves(),key=lambda m:m.uci())
        names=[m.uci() for m in legal]
        risk=dict(zip(names,est.risk(legal).tolist()))
        log=logs[ply];assert log["move"]==move and move in names
        note=log.get("kingGuard") or {}
        scores=note.get("values") or {}
        worlds=note.get("worlds",0)
        counts=note.get("counts") or {}
        native={key:hits/n for key,(n,hits) in counts.items() if n>0 and n==worlds and key in names}
        eligible=bool(note.get("completed") and move in scores and move in native)
        proposal=move
        band=[]
        if eligible:
            band=sorted((m for m in names if m in native and m in scores and scores[m]>=scores[move]-.2),
                        key=lambda m:(-scores[m],m))
            if min(risk[move],native[move])>=.25:
                safe=[m for m in band if max(risk[m],native[m])<=.05]
                if safe:proposal=safe[0]
        records.append(dict(ply=ply,original=move,proposal=proposal,names=names,band=band,
                            native=native.get(move) if eligible else None,recurrent=risk[move],source=log["source"]))
        m=chess.Move.from_uci(move);tracker.record_move(m);est.record_move(m)
    assert len(records)==len(logs)
    return dict(game=info["id"],opponent=info["opponent"],side=side,observations=len(private),
                sources={n:sha(folder/n) for n in ("summary.json","candidate.jsonl","replay.json")},rows=records)


def main():
    p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    assert sha(ROOT/p["filter"])==p["filterSha256"]
    folders=sorted((ROOT/p["source"]).glob("population-native-*/game"))
    assert len(folders)==48
    with ProcessPoolExecutor(4) as pool:claims=list(pool.map(propose,folders))
    save(out/"private-proposals.json",claims)
    groups={};examples=[];cal={}
    for folder,game in zip(folders,read(out/"private-proposals.json"),strict=True):
        replay=read(folder/"replay.json")
        assert all(sha(folder/n)==h for n,h in game["sources"].items())
        rows={r["ply"]:r for r in game["rows"]};board=FowBoard();opp=game["opponent"]
        totals=groups.setdefault(opp,Counter());bucket=cal.setdefault(opp,[])
        for ply,after in enumerate(replay["frames"][1:]):
            if ply in rows:
                r=rows[ply];legal=sorted(fow_moves(board),key=lambda m:m.uci())
                names=[m.uci() for m in legal];assert names==r["names"] and r["original"]==after["move"]
                danger=dict(zip(names,targets(board,legal).astype(bool).tolist()))
                a,b=r["original"],r["proposal"]
                orig=danger[a]
                totals["decisions"]+=1
                totals["nativeTableAvailable"]+=r["native"] is not None
                totals["nativeMoveLosesKing"]+=orig
                totals["actualAlternativeAvailable"]+=orig and not all(danger.values())
                totals["actualAlternativeInScoreBand"]+=orig and any(not danger[m] for m in r["band"])
                totals["changed"]+=a!=b
                totals["averted"]+=orig and not danger[b]
                totals["introduced"]+=danger[b] and not orig
                if r["native"] is not None:bucket.append((r["native"],r["recurrent"],int(orig)))
                if orig or a!=b:
                    examples.append(dict(game=game["game"],opponent=opp,ply=ply,move=a,suggestion=b,
                        chosenLoses=orig,proposedLoses=danger[b],nativeRisk=r["native"],recurrentRisk=r["recurrent"],
                        safeInBand=[m for m in r["band"] if not danger[m]],safeTotal=sum(not v for v in danger.values()),
                        source=r["source"]))
            board.push_uci(after["move"])
    calibration={}
    for opponent,rows in cal.items():
        v=np.array(rows);stats={}
        for j,key in enumerate(("native","recurrent")):
            mask=v[:,j]>=.25
            stats[key]=dict(n=len(v),brier=float(np.mean((v[:,j]-v[:,2])**2)),flags=int(mask.sum()),
                            realLossesFlagged=int(v[mask,2].sum()),totalLosses=int(v[:,2].sum()))
        calibration[opponent]=stats
    save(out/"worked-positions.json",examples)
    passed=sum(c["averted"] for c in groups.values())>=3 and all(c["introduced"]==0 and c["changed"]>0 for c in groups.values())
    save(out/"review.json",dict(games=len(folders),counts={k:dict(v) for k,v in groups.items()},calibration=calibration,
         qualifiesForNativeTest=passed,privateClaimSha256=sha(out/"private-proposals.json"),sourceSha256=sha(Path(__file__))))
    print(read(out/"review.json"),flush=True)


if __name__=="__main__":
    with compute_slot("test whether recurrent danger beliefs flag actual native losses"):main()
