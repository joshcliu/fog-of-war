"""Reconstruct terminal attack contacts, showing private observations and ambiguous identities."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, observation, fow_moves
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot


def game_contact(folder,s):
    side=s["color"]=="white"
    frames=read(folder/"replay.json")["frames"]
    board=FowBoard()
    # Piece identities are an offline referee annotation; the private model has no IDs.
    owners={sq:sq for sq in board.piece_map()}
    sightings={}
    last_ply=len(frames)-2
    for ply,frame in enumerate(frames[:-1]):
        view=frame[s["color"]]
        assert view==observation(board,side)
        for sq,piece in board.piece_map().items():
            if piece.color!=side and view[sq]==piece.symbol():
                sightings[owners[sq]]=(ply,sq,piece.symbol())
        move=chess.Move.from_uci(frames[ply+1]["move"])
        src,dst=move.from_square,move.to_square
        if board.is_en_passant(move):
            captured=dst-8 if board.turn else dst+8
            owners.pop(captured)
        if board.is_castling(move):
            rook=chess.square(7 if dst>src else 0,chess.square_rank(src))
            owners[(src+dst)//2]=owners.pop(rook)
        owners[dst]=owners.pop(src)
        board.push(move)
        assert set(owners)==set(board.piece_map())
    king=board.king(side)
    attackers=[]
    for sq in board.attackers(not side,king):
        identity=owners[sq]
        last=sightings.get(identity)
        attackers.append(dict(square=chess.square_name(sq),piece=board.piece_at(sq).symbol(),
                    visibleBefore=frames[last_ply][s["color"]][sq]!="?",
                    pliesSinceContact=last_ply-last[0] if last else None,
                    lastSquare=chess.square_name(last[1]) if last else None,
                    lastSymbol=last[2] if last else None))
    assert attackers
    # A move that avoids immediate capture might still lose a few plies later.
    board.pop()
    saves=[]
    for m in fow_moves(board):
        board.push(m)
        if not board.is_attacked_by(not side,board.king(side)):
            saves.append(m.uci())
        board.pop()
    terminal_row=json.loads((folder/"candidate.jsonl").read_text().splitlines()[-1])
    # Some games start the losing side's turn already defeated via an opponent action.
    assert board.turn==side and terminal_row["ply"]==last_ply and terminal_row["move"]==frames[-1]["move"]
    return dict(id=s["id"],ply=last_ply,king=chess.square_name(king),op=s["opponent"],color=s["color"],
                move=terminal_row["move"],source=terminal_row["source"],boardCount=terminal_row["currentWorlds"],
                clock=terminal_row["inputClockSeconds"],attackers=attackers,oneMoveEscapes=len(saves),replay=sha(folder/"replay.json"))


def main():
    base=ROOT/"results/sketch5-slider-rays-origins-2026-11-14-rc1"
    cases=[]
    for s in read(base/"protocol.json")["games"]:
        folder=base/s["id"]/"game"
        game=read(folder/"summary.json")
        if s["stage"]=="population" and game["score"]==0 and game["reason"]=="King capturable":
            cases.append(game_contact(folder,s))
    stats=Counter()
    for g in cases:
        sliders=[a for a in g["attackers"] if a["piece"].lower() in "brq"]
        if sliders:
            stats["sliderEndings"]+=1
            if all(not s["visibleBefore"] for s in sliders): stats["allSlidersHidden"]+=1
            ages=[s["pliesSinceContact"] for s in sliders if s["pliesSinceContact"] is not None]
            stats["sliderSeenWithinFourPlies"]+=bool(ages) and min(ages)<=4
            stats["sliderNeverObserved"]+=not ages
            stats["sliderOrOtherEscapeOnTruth"]+=g["oneMoveEscapes"]>0
        stats[g["source"]]+=1
    save(ROOT/"results/private-slider-rays-rc1/terminal-contacts.json",dict(terminalLosses=len(cases),
         summary=stats,cases=cases,note="Attacker identity follows the referee history for diagnosis only, including pawn promotion. Availability of a one-ply escape is referee hindsight."))
    print(len(cases),dict(stats))


if __name__=="__main__":
    with compute_slot("audit private sightings of terminal attackers on fresh games"):
        main()
