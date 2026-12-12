"""Audit belief witnesses against the public fact that a turn was reached."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.suffix_witness.probe_v3 import canon

ID="local-witness-survival-2026-11-15-v1"


def terminal(board,reps):
    end=outcome(board,reps)
    return None if end is None else end[1]


def witness(w, private, cp):
    end,parent,moves=w
    side=private["side"]=="white"
    fen=FowBoard(parent)
    reps=Counter({position_key(fen):1})
    views=private["observations"]
    assert len(moves)==len(views)-cp-1
    violation=None
    for j in range(len(moves)+1):
        assert observation(fen,side)==views[cp+j]
        reason=terminal(fen,reps)
        if reason and violation is None:
            violation=dict(ply=cp+j,reason=reason,opponentCouldCapture=fen.turn!=side,fen=fen.fen(en_passant="fen"))
        if j<len(moves):
            a=moves[j]
            m=chess.Move(a[0],a[1],promotion=a[2] or None)
            assert m in fow_moves(fen)
            if fen.turn==side:assert m.uci()==private["ownMoves"][str(cp+j+1)]
            fen.push(m)
            reps[position_key(fen)]+=1
    assert canon(fen.fen(en_passant="fen"))==end
    return violation


def collect(plan,study):
    folder=ROOT/study["output"]
    rows=[]
    for c in study["cases"]:
        priv=read(ROOT/c["private"])
        sealed=read(folder/c["id"]/"sealed.json")
        if "layers" in sealed:
            cp=sealed["checkpoint"]
            ws=sealed["layers"][-1]["witnesses"] if sealed["layers"] else []
        else:
            cp=sealed["checkpointPly"]
            ws=sealed["burst"]
        # The mother game's physical path is used only as an independent negative control.
        frames=read(ROOT/plan["mothers"][c["id"]])["frames"]
        board=FowBoard()
        reps=Counter({position_key(board):1})
        for j,v in enumerate(priv["observations"]):
            assert observation(board,priv["side"]=="white")==v and terminal(board,reps) is None
            if j+1<len(priv["observations"]):
                board.push_uci(frames[j+1]["move"]);reps[position_key(board)]+=1
        assert len({w[0] for w in ws})==len(ws)
        failures=[]
        for w in ws:
            bad=witness(w,priv,cp)
            if bad:failures.append(dict(target=w[0],first=bad))
        rows.append(dict(case=c["id"],cohort=c["cohort"],ply=len(priv["observations"])-1,cp=cp,
                         witnesses=len(ws),failed=len(failures),violations=failures))
    return rows


def main():
    p=read(ROOT/"benchmarks/plans"/(ID+".json"));out=ROOT/p["output"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    for name,h in p["pins"].items():assert sha(ROOT/name)==h,name
    report={}
    for tag,path in p["studies"].items():
        study=read(ROOT/path)
        rows=collect(p,study)
        save(out/(tag+".json"),rows)
        report[tag]=dict(histories=len(rows),withSupport=sum(r["witnesses"]>0 for r in rows),
                         witnesses=sum(r["witnesses"] for r in rows),invalid=sum(r["failed"] for r in rows),
                         affected=sum(r["failed"]>0 for r in rows),
                         allInvalid=sum(0<r["witnesses"]==r["failed"] for r in rows),
                         reasons=Counter(v["first"]["reason"] for r in rows for v in r["violations"]))
    save(out/"result.json",dict(panels=report,
         nativePrototypeGate=all(r["affected"]>=2 for r in report.values())))
    print(report)

if __name__=="__main__":
    with compute_slot("test whether recorded private belief paths survive all historical turns"):
        main()
