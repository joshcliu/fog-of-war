"""Separate private evidence from retrospective grading of the two v34 finishes."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee
from baseline import candidates

def grade(game, white):
    board=referee.FowBoard()
    frames=game["frames"]
    for frame in frames[1:-1]:
        board.push_uci(frame["move"])
    assert board.turn==white
    side="white" if white else "black"
    before=frames[-2][side]
    selected=chess.Move.from_uci(frames[-1]["move"])
    apparent,_=candidates(before,white,board.castling_rights)
    visible_pieces=apparent.copy()
    visible_pieces.push(selected)
    visible_attackers=[chess.square_name(m.from_square) for m in referee.fow_moves(visible_pieces)
                       if m.to_square==visible_pieces.king(white)]
    actual=[]
    for move in referee.fow_moves(board):
        child=board.copy()
        child.push(move)
        threats=[m for m in referee.fow_moves(child) if m.to_square==child.king(white)]
        actual.append((move.uci(),[chess.square_name(m.from_square) for m in threats]))
    attackers=dict(actual)[selected.uci()]
    return dict(id=game["id"],side=side,ownMove=selected.uci(),lastOpponentMove=frames[-2]["move"],
                captured=board.piece_at(selected.to_square).symbol(),clockBefore=frames[-2]["clocks"][int(not white)],
                actualAttackers=attackers,visibleBoardAttackers=visible_attackers,
                lastSightingOfAttackSquares={sq:next(((f["ply"],f[side][chess.parse_square(sq)]) for f in reversed(frames[:-1])
                   if f[side][chess.parse_square(sq)]!="?"),None) for sq in attackers},
                legalAlternatives=len(actual)-1,alternativesSurvivingNextPly=[m for m,attacks in actual if not attacks])
if __name__=="__main__":
    base=ROOT/"results/arena-greek-v34-mobility-2026-11-22"
    out=[]
    for gid in json.loads((base/"summary.json").read_text())["losses"]:
        game=json.loads((base/(gid+".json")).read_text())
        out.append(grade(game,game["white"]=="Greek Gift"))
    (base/"ending-audit.json").write_text(json.dumps(out,indent=2)+"\n")
    print(out)
