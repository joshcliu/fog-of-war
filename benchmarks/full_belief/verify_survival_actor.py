"""Compare private attack certificates against the official post-move boards."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.full_belief.survival_actor import certain_loss,DESIGN
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save
from uniform_random import candidates,ObservationTracker
from referee import FowBoard,observation,fow_moves
import chess


def check(board, bot, counts):
    private,legal=candidates(bot.current,board.turn,bot.rights,bot.previous)
    assert set(legal)==set(fow_moves(board))
    mask=sum(chess.BB_SQUARES[i] for i,c in enumerate(bot.current) if c!="?")
    for move in legal:
        certified=certain_loss(private,mask,move)
        board.push(move)
        actual=board.king(board.turn) is not None and board.is_attacked_by(board.turn,board.king(not board.turn))
        board.pop()
        assert not certified or actual,(board.fen(),move,bot.current)
        counts.update(moves=1,certificates=int(certified),attacked=int(actual))
        if board.is_castling(move):counts["castles"]+=1
        if board.is_en_passant(move):counts["enPassant"]+=1
        if move.promotion:counts["promotions"]+=1


def main():
    d=read(DESIGN)
    inputs=ROOT/"results/local-survival-actor-inputs-2026-11-18-v1"
    games=read(inputs/"ordinary.json")
    source={r["id"]:r for r in read(ROOT/d["source"])["cases"]}
    counts=Counter()
    for r in games:
        path=(ROOT/source[r["id"]]["trace"]).with_name("replay.json")
        frames=read(path)["frames"]
        board=FowBoard()
        seats={s:ObservationTracker(s) for s in (True,False)}
        for i,f in enumerate(frames[:-1]):
            for s,tr in seats.items():tr.observe(f["white" if s else "black"])
            actor=seats[board.turn]
            check(board,actor,counts)
            move=chess.Move.from_uci(frames[i+1]["move"])
            actor.record_move(move);board.push(move)
    special=Counter()
    for fen in ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","7k/P7/8/8/8/8/7p/K7 w - - 0 1",
                "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"):
        b=FowBoard(fen)
        if b.ep_square is not None:
            base=FowBoard("4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1")
            tr=ObservationTracker(True);tr.observe(observation(base,True))
        else:tr=ObservationTracker(b.turn)
        tr.observe(observation(b,b.turn));check(b,tr,special)
    assert all(special[k]>0 for k in ("enPassant","castles","promotions"))
    save(inputs/"certificate-check.json",dict(games=len(games),actual=dict(counts),special=dict(special)))
    print(dict(counts),dict(special))

if __name__=="__main__":
    with compute_slot("verify private simulated actor across every actual legal menu"):main()
