"""Audit immediate-loss sets of competing moves across the same private root boards."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/paired-exposure-worlds-2026-11-16-v1.json"


def compare(log, original, menu):
    note=log.get("kingGuard") or {}
    scores=note.get("values") or {}
    n=note.get("worlds",0)
    counts=note.get("counts") or {}
    roots=list(dict.fromkeys(log.get("roots") or []))[:32]
    if not note.get("completed") or not n or original not in scores or counts.get(original,[0])[0]!=n:
        return original,{"stage":"unavailable"}
    base=counts[original][1]/n
    data=dict(stage="insufficient roots or zero baseline risk",base=base,roots=len(roots))
    if base==0 or len(roots)<8:return original,data
    alternatives=[m for m in menu if m!=original and m in scores and counts.get(m,[0])[0]==n and
                  scores[m]>=scores[original]-.2 and counts[m][1]/n<=base-.05]
    data["stage"]="no eligible score and full-guard alternative"
    if not alternatives:return original,data
    offers=[original]+alternatives
    moves=[chess.Move.from_uci(m) for m in offers]
    sets={m:0 for m in offers}
    for i,fen in enumerate(roots):
        w=FowBoard(fen)
        if {m.uci() for m in fow_moves(w)} != menu:
            raise ValueError("Recorded root disagrees with private legal menu")
        for m,exposed in zip(offers,targets(w,moves),strict=True):
            if exposed:sets[m] |= 1<<i
    valid=[]
    counterexamples=[]
    for m in alternatives:
        rescued=(sets[original] & ~sets[m]).bit_count()
        introduced=(sets[m] & ~sets[original]).bit_count()
        if rescued>=2 and introduced==0:valid.append((m,rescued))
        counterexamples.append(dict(move=m,rescued=rescued,newlyExposed=introduced,nativeValue=scores[m]))
    data.update(stage="no paired dominance",sampleLosses=sets[original].bit_count(),comparisons=counterexamples)
    if not valid:return original,data
    best,rescued=min(valid,key=lambda item:(-scores[item[0]],-item[1],item[0]))
    data.update(stage="substitution",rescued=rescued,alternateRisk=counts[best][1]/n,
                originalValue=scores[original],alternateValue=scores[best])
    return best,data


def seal(folder):
    desc=read(folder/"summary.json")
    assert not desc["failure"] and desc["stage"]=="population"
    side=desc["color"];white=side=="white"
    replay=read(folder/"replay.json")
    notes={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").open())}
    # Only observation texts and own output moves cross this boundary.
    frames=[(f[side],replay["frames"][i+1]["move"] if (i%2==0)==white else None)
            for i,f in enumerate(replay["frames"][:-1])]
    tracker=ObservationTracker(white);decisions=[]
    for i,(text,move) in enumerate(frames):
        tracker.observe(text)
        if move is None:continue
        menu={m.uci() for m in tracker.legal_moves()}
        assert move in menu and move==notes[i]["move"]
        choice,detail=compare(notes[i],move,menu)
        assert choice in menu
        decisions.append(dict(ply=i,original=move,choice=choice,detail=detail))
        tracker.record_move(chess.Move.from_uci(move))
    assert len(decisions)==len(notes)
    return dict(folder=str(folder.relative_to(ROOT)),side=side,opponent=desc["opponent"],
                hashes={k:sha(folder/k) for k in ("candidate.jsonl","replay.json","summary.json")},decisions=decisions)


def main():
    p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    folders=[d for s in p["sources"] for d in sorted((ROOT/s).glob("population-*/game"))]
    assert len(folders)==96
    with ProcessPoolExecutor(4) as pool:
        sealed=list(pool.map(seal,folders))
    save(out/"decisions.json",sealed)
    totals={};stages={};examples=[]
    for record in read(out/"decisions.json"):
        folder=ROOT/record["folder"]
        assert all(sha(folder/k)==v for k,v in record["hashes"].items())
        arm=folder.parent.parent.name
        counts=totals.setdefault(arm,Counter())
        stage=stages.setdefault(arm,Counter())
        replay=read(folder/"replay.json")
        assert not replay["warnings"] and not replay.get("failedSide")
        notes={r["ply"]:r for r in record["decisions"]};board=FowBoard()
        for i,after in enumerate(replay["frames"][1:]):
            if i in notes:
                row=notes[i];a=row["original"];b=row["choice"]
                assert a==after["move"]
                danger=targets(board,[chess.Move.from_uci(a),chess.Move.from_uci(b)]).astype(bool).tolist()
                counts.update(turns=1,chosenLost=int(danger[0]),changed=int(a!=b),
                              avoided=int(danger==[True,False]),introduced=int(danger==[False,True]))
                stage[row["detail"]["stage"]]+=1
                if danger[0] or a!=b:
                    examples.append(dict(game=folder.parent.name,arm=arm,ply=i,original=a,alternative=b,
                                         actualLoss=danger,**row["detail"]))
            board.push_uci(after["move"])
    save(out/"examples.json",examples)
    qualifies=sum(v["avoided"] for v in totals.values())>=3 and all(v["avoided"]>=1 and not v["introduced"] for v in totals.values())
    save(out/"review.json",dict(games=len(folders),counts={k:dict(v) for k,v in totals.items()},
         stages={k:dict(v) for k,v in stages.items()},qualifies=qualifies,
         sourceSha256=sha(Path(__file__)),privateSha256=sha(out/"decisions.json")))
    print(read(out/"review.json"),flush=True)


if __name__=="__main__":
    with compute_slot("check paired immediate risk on archived native search worlds"):main()
