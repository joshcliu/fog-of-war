"""Grade sealed tactical-menu predictions using the reached player's own legal menu."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, position_key, outcome
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.tactical_menu_study import ID, ARMS, ROOT, read, save, sha
from benchmarks.exchange_choice.tactical_menus import menu_key


def reached(spec, rows):
    replay=read(ROOT/spec["replay"])
    frames=replay["frames"]
    white=spec["side"]=="white"
    tracker=ObservationTracker(white)
    board=FowBoard()
    counts=Counter([position_key(board)])
    requests={min(r["ply"]+2,len(frames)-1):[] for r in rows}
    for r in rows:
        assert frames[r["ply"]+1]["move"]==r["move"]
        requests[min(r["ply"]+2,len(frames)-1)].append(r)
    labels={}
    for i,f in enumerate(frames):
        if i:
            move=chess.Move.from_uci(f["move"])
            if board.turn==white:
                tracker.record_move(move)
            board.push(move)
            counts[position_key(board)]+=1
        view=f[spec["side"]]
        tracker.observe(view)
        if i not in requests:
            continue
        end=outcome(board,counts)
        if i==len(frames)-1:
            assert end is not None and end[0]==replay["result"]
        if end:
            points={"1-0":float(white),"0-1":float(not white),"1/2-1/2":.5}[end[0]]
            label=menu_key(board,points)
        else:
            assert board.turn==white
            targets=set()
            for m in tracker.legal_moves():
                dest=m.to_square
                if view[m.from_square].lower()=="p" and view[dest]=="-" and chess.square_file(m.from_square)!=chess.square_file(dest):
                    dest+=-8 if white else 8
                ch=view[dest]
                if ch.isalpha() and ch.isupper()!=white:
                    targets.add(ch.lower()+chess.square_name(dest))
            label=",".join(sorted(targets)) or "empty"
            assert label==menu_key(board,None)
        for r in requests[i]:
            labels[r["ply"]]=label
    return labels


def grade():
    path=ROOT/f"benchmarks/plans/{ID}.json"
    plan=read(path);folder=ROOT/plan["output"]
    receipt=read(folder/"receipt.json")
    assert read(folder/"protocol.json")==plan and receipt["protocol"]==sha(path)
    assert receipt["forecast"]==sha(folder/"forecasts.json") and receipt["model"]==sha(folder/"model.json")
    assert all(sha(ROOT/k)==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    records=read(folder/"forecasts.json")
    assert len(records)==3*len(plan["test"])==receipt["rows"]
    by_game=defaultdict(list)
    for r in records:
        if r["status"]=="sealed":
            by_game[r["game"]].append(r)
    cases=[]
    for spec in plan["test"]:
        rows=by_game[spec["game"]]
        if not rows:
            continue
        labels=reached(spec,rows)
        for r in rows:
            y=labels[r["ply"]]
            brier={}
            true_mass={}
            for arm in ARMS:
                dist=r["forecasts"][arm]
                assert all(0<=p<=1+1e-9 for p in dist.values()) and abs(sum(dist.values())-1)<1e-7
                true_mass[arm]=dist.get(y,0)
                brier[arm]=1+sum(p*p for p in dist.values())-2*true_mass[arm]
            cases.append(dict(game=spec["game"],seed=spec["seed"],opponent=spec["opponent"],phase=r["phase"],ply=r["ply"],
                              label=y,move=r["move"],roots=r["rootCount"],brier=brier,mass=true_mass,elapsed=r["seconds"]))
    by_seed=defaultdict(list)
    for r in cases:by_seed[r["seed"]].append(r)
    counts=np.array([len(rows) for rows in by_seed.values()])
    sums=np.array([[sum(r["brier"][a] for r in rows) for a in ARMS] for rows in by_seed.values()])
    rng=np.random.default_rng(plan["seed"])
    picks=rng.integers(len(counts),size=(20000,len(counts)))
    boot=sums[picks].sum(1)/counts[picks].sum(1)[:,None]
    def compare(control,proposed):
        paired=boot[:,ARMS.index(control)]-boot[:,ARMS.index(proposed)]
        cells=defaultdict(list)
        for r in cases:cells[r["opponent"]].append(r["brier"][control]-r["brier"][proposed])
        return dict(mean=float((sums[:,ARMS.index(control)].sum()-sums[:,ARMS.index(proposed)].sum())/counts.sum()),
                    interval=np.quantile(paired,[.025,.975]).tolist(),opponents={k:np.mean(v) for k,v in cells.items()})
    contrasts={f"{new}Over{old}":compare(old,new) for old,new in (("baseFour","fittedGrouped"),("baseFour","baseGrouped"),
                 ("base","fitted"),("uniform","fittedGrouped"),("baseGrouped","fittedGrouped"),("baseFour","fittedFour"),("uniform","base"))}
    group=contrasts["baseGroupedOverbaseFour"]
    fitted=contrasts["fittedGroupedOverbaseFour"]
    result=dict(status=dict(Counter(r["status"] for r in records)),origins=len(by_seed),testGames=len(by_game),
                scores={a:np.mean([r["brier"][a] for r in cases]) for a in ARMS},cases=cases,contrasts=contrasts,
                opponentCounts=dict(Counter(r["opponent"] for r in cases)),
                fullSupport=sum(r["mass"]["base"]>0 for r in cases),
                fourSupport={a:sum(r["mass"][a]>0 for r in cases) for a in ("baseFour","baseGrouped","fittedGrouped")},
                eightOrMoreTargets=sum(r["label"].count(",")>=7 for r in cases),
                medianFullDiagnosticSeconds=float(np.median([r["elapsed"] for r in cases])),
                forecastReceipt=receipt,gradeHash=sha(Path(__file__)),
                groupedEarnedDecisionTest=bool(len(counts)>=32 and group["interval"][0]>0 and min(group["opponents"].values())>=0),
                fittedEarnedDecisionTest=bool(len(counts)>=32 and fitted["interval"][0]>0 and min(fitted["opponents"].values())>=0 and
                                              contrasts["fittedOverbase"]["interval"][0]>0 and contrasts["fittedGroupedOveruniform"]["interval"][0]>0))
    out=ROOT/"results"/(ID.replace("sketch5-","local-")+"-review.json")
    if out.exists():assert read(out)==result
    else:save(out,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("cases","forecastReceipt")},indent=2))


if __name__=="__main__":
    with compute_slot("grade sealed tactical-menu forecasts against actual private moves"):grade()
