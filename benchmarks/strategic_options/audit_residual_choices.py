"""Join referee truth only after private selection, for attribution of wider root support."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def placement(board):
    pieces=board.piece_map()
    return "".join(pieces[i].symbol() if i in pieces else "-" for i in range(64))


def exposed_after(board,move):
    player=board.turn
    target=board.piece_type_at(move.to_square)
    if target==chess.KING:
        return False
    board.push(move)
    try:
        return bool(board.attackers(board.turn,board.king(player)))
    finally:
        board.pop()


def audit(selection):
    sealed=read(selection)
    by_folder=defaultdict(dict)
    for d in sealed["observations"]:
        by_folder[d["folder"]][d["ply"]]=d
    counts=Counter()
    changed=[]
    for folder,decisions in by_folder.items():
        path=ROOT/folder
        frames=read(path/"replay.json")["frames"]
        with (path/"candidate.jsonl").open() as f:
            rows={row["ply"]:row for row in map(json.loads,f) if row["ply"] in decisions}
        truth=FowBoard()
        for ply,frame in enumerate(frames):
            if ply:
                truth.push_uci(frame["move"])
            if ply not in decisions:
                continue
            c=decisions[ply];row=rows[ply];assert c["digest"]==row["digest"]
            actual=placement(truth)
            assert actual==frame["board"]
            moves=[chess.Move.from_uci(a) for a in c["actions"]]
            assert all(m in fow_moves(truth) for m in moves)
            truth_risk=[exposed_after(truth,m) for m in moves]
            native_reply=frames[ply+2]["move"] if ply+2<len(frames) else None
            roots=[FowBoard(fen) for fen in row["roots"]+row["residualSample"]["extra"]]
            matches=[];supports=[];risk=[[],[]]
            for board in roots:
                matches.append(placement(board)==actual)
                legal=fow_moves(board)
                assert all(m in legal for m in moves)
                for i,m in enumerate(moves):
                    risk[i].append(exposed_after(board,m))
                if native_reply:
                    board.push(moves[0])
                    supports.append(chess.Move.from_uci(native_reply) in fow_moves(board))
            counts["decisions"]+=1
            counts["observedReplies"]+=native_reply is not None
            for n in (32,128):
                counts["placement"+str(n)]+=any(matches[:n])
                counts["replyPossible"+str(n)]+=any(supports[:n])
                for i,real in enumerate(truth_risk):
                    counts["availableCapturesOnTruth"+str(n)]+=real
                    counts["coveredTrueCapture"+str(n)]+=real and any(risk[i][:n])
            if c["deep"]!=c["wide"]:
                material=sum((len(truth.pieces(t,truth.turn))-len(truth.pieces(t,not truth.turn)))*v
                             for t,v in ((chess.PAWN,1),(chess.KNIGHT,3),(chess.BISHOP,3),(chess.ROOK,5),(chess.QUEEN,9)))
                changed.append(dict(folder=folder,ply=ply,side=c["side"],deep=c["actions"][c["deep"]],wide=c["actions"][c["wide"]],
                                    material=material,trueRisk=truth_risk,actions=c["actions"],
                                    sampledRiskCounts={n:[sum(r[:n]) for r in risk] for n in (32,128)},
                                    truePlacement={n:any(matches[:n]) for n in (32,128)},actualReply=native_reply))
    assert counts["decisions"]==len(sealed["observations"])
    return dict(selectionHash=sha(selection),counts=dict(counts),changed=changed)


if __name__=="__main__":
    with compute_slot("audit root support after private choices are sealed"):
        design=read(Path(__file__).resolve().with_name("residual_clock.json"))
        source=ROOT/"results"/design["selector"]/"selection.json"
        result=audit(source)
        destination=ROOT/"results/local-residual-root-support-2026-11-17-v1/review.json"
        save(destination,result)
        print(result["counts"])
