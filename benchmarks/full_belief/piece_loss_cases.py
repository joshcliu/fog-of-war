"""Find sustained rook/queen losses and report what the mover could see beforehand."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.piece_hazard import VALUE
from benchmarks.submission_composition.study import read, save, sha


def margin(frame, side):
    return sum((1 if c.isupper()==side else -1)*VALUE[chess.Piece.from_symbol(c).piece_type]
               for c in frame["board"] if c != "-")


def main():
    out=ROOT/"results/local-private-piece-survival-2026-11-18-v1"
    archive=read(out/"games.json")
    forecasts=defaultdict(list)
    for r in read(out/"predictions.json"):
        forecasts[r["g"],r["p"]].append(r)
    events=[]
    for i, game in enumerate(archive):
        if game["split"]!="test":continue
        path=ROOT/game["game"]; frames=read(path/"replay.json")["frames"];side=game["side"]=="white"
        logs={r["ply"]:r for r in map(json.loads,(path/"candidate.jsonl").read_text().splitlines())}
        for ply in sorted(logs):
            if ply+4>=len(frames) or ply<8:continue
            m0=margin(frames[ply],side);m4=margin(frames[ply+4],side)
            if m0 < -2 or m0-m4<3:continue
            lost=next((r for r in forecasts[i,ply] if r["death"]==2 and r["role"].lower() in ("r","q")),None)
            if lost is None:continue
            a,b=map(chess.Move.from_uci,[frames[ply+1]["move"],frames[ply+2]["move"]])
            victim=lost["to"]
            assert b.to_square==victim
            piece=frames[ply+1]["board"][b.from_square]
            visible=frames[ply][game["side"]][b.from_square]==piece
            row=logs[ply];exact=0;target=0;uncovered=0
            for fen in row["roots"]:
                board=FowBoard(fen);board.push(a)
                vulnerable=board.is_attacked_by(not side,victim)
                target+=int(vulnerable)
                uncovered+=int(vulnerable and not board.is_attacked_by(side,victim))
                exact+=int(board.piece_at(b.from_square)==chess.Piece.from_symbol(piece) and board.is_pseudo_legal(b))
            events.append(dict(game=game["game"],seed=game["seed"],style=game["style"],side=game["side"],
                               score=read(path/"summary.json")["score"],ply=ply,priorMargin=m0,followingMargin=m4,
                               privateView=frames[ply][game["side"]],line=[f["move"] for f in frames[ply+1:ply+5]],
                               victim=lost["role"],location=chess.square_name(victim),ownPieceMoved=lost["to"]!=lost["square"],
                               attacker=piece,attackerVisible=visible,exactRoots=exact,targetRoots=target,unprotectedRoots=uncovered,
                               roots=len(row["roots"]),risk=lost["risks"],source=row["source"]))
            break
    report=dict(rule="Earliest turn per game from ply 8 with material >= -2, a queen or rook captured on the next reply, and a net drop of at least three pawns four plies later, requiring that the fourth ply exists. Only played actions. Forecast horizon is six plies.",events=events,
                summary=dict(games=48,qualifying=len(events),byGameScore=dict(Counter(str(e["score"]) for e in events)),
                             moved=sum(e["ownPieceMoved"] for e in events),visible=sum(e["attackerVisible"] for e in events),
                             exactSupported=sum(e["exactRoots"]>0 for e in events),targetSupported=sum(e["targetRoots"]>0 for e in events),
                             noRoots=sum(e["roots"]==0 for e in events)),code=sha(Path(__file__)))
    save(out/"sustained-losses.json", report)
    print(json.dumps(report["summary"]))


if __name__=="__main__":
    with compute_slot("locate sustained material losses in frozen private game histories"):main()
