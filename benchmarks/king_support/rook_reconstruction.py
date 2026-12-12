"""Postgame case study of the hidden reply to Black's second rook invasion in 729117210."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.checkpoint_routing.paired_reply import setup,restore


def main():
    import chess
    from referee import FowBoard, fow_moves, observation
    out=ROOT/"results/sketch5-king-support-games-2026-11-17-rc1-package2"
    game=out/"support/support-population-frozen-729117210-black/game"
    logs=game/"candidate.jsonl"
    from benchmarks.search_value_checkpoint.study import metrics
    row=next(r for r in metrics(logs) if r["ply"]==45)
    replay=read(game/"replay.json")
    side="black"
    events=[e for e in replay["protocol"]["events"] if e["ply"]<=45 and e["side"]==side]
    history=dict(side=side, observations=[e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64],
                 ownMoves={str(e["ply"]):e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ") and e["ply"]<45})
    assert len(history["observations"])==46
    setup(out/"release/package", True)
    import fow_rust
    native, menu=restore(history,729117210)
    assert native.size()==row["currentWorlds"]==2330 and row["snapshot"]["coverage"]=="exact"
    worlds=native.get_by_index(list(range(native.size())))
    assert len(set(worlds))==len(worlds) and set(row["roots"])<=set(worlds)
    move=chess.Move.from_uci(row["move"]); assert move.uci()=="e8e1" and move.uci() in menu
    def responses(fens):
        counts=Counter();available=0
        for fen in fens:
            board=FowBoard(fen)
            assert not board.turn and observation(board,False)==history["observations"][-1] and move in fow_moves(board)
            board.push(move)
            captures=[m for m in fow_moves(board) if m.to_square==move.to_square and board.is_capture(m)]
            available+=bool(captures)
            counts.update(m.uci() for m in captures)
        return dict(boards=len(fens),anyReplyCapturingRook=available,captures=dict(sorted(counts.items())))
    key="rook-invasion-reconstruction"
    before=dict(ply=45,move=move.uci(),side=side,method="post hoc full enumeration with the local diagnostic native build",
                nativeSha256=sha(Path(fow_rust.__file__)),traceSha256=sha(logs),privateView=history["observations"][-1],
                sampled=responses(row["roots"]),rebuilt=responses(worlds),searchSelector=row["kingSupport"])
    target=out/(key+".json")
    if target.exists():
        assert read(target)==before
    else:
        save(target,before)

    def viable(fens):
        counts=Counter()
        by_reply=Counter()
        for fen in fens:
            board=FowBoard(fen)
            board.push(move)
            if board.is_attacked_by(chess.WHITE,board.king(chess.BLACK)):
                counts["blackKingAlreadyLost"]+=1
                continue
            free=can_take=False
            for m in list(fow_moves(board)):
                if m.to_square!=move.to_square or not board.is_capture(m):
                    continue
                board.push(m)
                if not board.is_attacked_by(chess.BLACK,board.king(chess.WHITE)):
                    by_reply[m.uci()]+=1
                    can_take=True
                    if not any(x.to_square==move.to_square and board.is_capture(x) for x in fow_moves(board)):
                        free=True
                board.pop()
            counts["safeRookCapture"]+=can_take
            counts["noImmediateRecaptureOnSquare"]+=free
        return dict(boards=len(fens),counts=counts,repliesPassingKingSafety=by_reply)
    actual_board=FowBoard()
    for frame in replay["frames"][1:46]:
        actual_board.push_uci(frame["move"])
    assert observation(actual_board,False)==history["observations"][-1]
    outcomes=dict(sample=viable(row["roots"]),broad=viable(worlds),referee=viable([actual_board.fen(en_passant="fen")]))
    save(out/(key+"-viable.json"),outcomes)
    print(outcomes)
    actual=replay["frames"][47]["move"]
    print(row["move"],actual,before["sampled"],before["rebuilt"])

if __name__=="__main__":
    with compute_slot("rebuild the hidden rook recapture from Black's full private transcript"):
        main()
