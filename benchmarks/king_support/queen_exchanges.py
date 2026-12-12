"""Reconstruct two quiet queen losses from Black's private prefix and enumerate safe reply captures."""
from collections import Counter
from pathlib import Path
from random import Random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_routing.paired_reply import setup,restore
from benchmarks.compute_slot import compute_slot
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard, fow_moves, observation
import chess


def grade(fens, view, move):
    counts=Counter()
    squares=Counter()
    for fen in fens:
        b=FowBoard(fen)
        assert not b.turn and observation(b,False)==view and move in fow_moves(b)
        assert b.piece_type_at(move.from_square)==chess.QUEEN and not b.is_capture(move)
        b.push(move)
        if b.is_attacked_by(True,b.king(False)):
            counts["blackKingLost"]+=1
            continue
        takes=[]
        undefended=False
        for m in list(fow_moves(b)):
            if m.to_square!=move.to_square or not b.is_capture(m):continue
            b.push(m)
            if not b.is_attacked_by(False,b.king(True)):
                takes.append(m.uci())
                if not any(q.to_square==move.to_square and b.is_capture(q) for q in fow_moves(b)):
                    undefended=True
            b.pop()
        squares.update(takes)
        counts["queenCanBeSafelyTaken"]+=bool(takes)
        counts["noImmediateRecaptureOnSquare"]+=undefended
    return dict(boards=len(fens),counts=counts,byReply=squares)


def main():
    out=ROOT/"results/sketch5-king-support-games-2026-11-17-rc1-package2"
    setup(out/"release/package",True)
    import fow_rust
    archive=read(out/"independent-review.json")["archive"]
    cases=[]
    for seed,end,uci in ((729117206,35,"b6c7"),(729117208,67,"c6d5")):
        folder=out/"support"/f"support-population-frozen-{seed}-black"/"game"
        replay=read(folder/"replay.json")
        r=next(row for row in metrics(folder/"candidate.jsonl") if row["ply"]==end)
        events=[e for e in replay["protocol"]["events"] if e["side"]=="black" and e["ply"]<=end]
        history=dict(side="black",observations=[e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64],
                     ownMoves={str(e["ply"]):e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ") and e["ply"]<end})
        assert len(history["observations"])==end+1 and r["move"]==uci
        native,menu=restore(history,seed)
        assert uci in menu
        size=native.size()
        pool=native.get_by_index(list(range(size)) if size<=8192 else Random(seed+1).sample(range(size),8192))
        matches_original_set = size<=8192 and size==r["currentWorlds"] and set(r["roots"])<=set(pool)
        view=history["observations"][-1]; move=chess.Move.from_uci(uci)
        result=dict(seed=seed,ply=end,action=uci,loggedSize=r["currentWorlds"],loggedCoverage=r["snapshot"]["coverage"],
                    rebuiltSize=size,allLoggedRootsInSameSizeExhaustiveReconstruction=matches_original_set,
                    sampled=grade(r["roots"],view,move),widerReconstruction=grade(pool,view,move))
        real=FowBoard()
        for frame in replay["frames"][1:end+1]:
            real.push_uci(frame["move"])
        result.update(referee=grade([real.fen(en_passant="fen")],view,move),actualReply=replay["frames"][end+2]["move"],
                      actualAttackerWasVisible=view[chess.Move.from_uci(replay["frames"][end+2]["move"]).from_square]!="?",
                      archive=archive,native=sha(Path(fow_rust.__file__)),folder=str(folder.relative_to(ROOT)))
        cases.append(result)
        print(seed,size,result["loggedSize"],result["sampled"]["counts"],result["widerReconstruction"]["counts"],
              result["widerReconstruction"]["byReply"].get(result["actualReply"],0),flush=True)
    save(out/"queen-reply-reconstruction.json",dict(cases=cases,notes="Retrospective examples selected after outcome. The local diagnostic replay runs the private ledger to completion at each ply; its population can differ from what the live clock admitted. Counts are conditional on sampled worlds. Neither a calibrated opponent probability nor a full-game counterfactual."))

if __name__=="__main__":
    with compute_slot("independent private-prefix reconstruction of two actual queen losses"):
        main()
