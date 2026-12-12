"""Postgame audit of when the losing player could last see a terminal attacker."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot


def last_seen(boards,frames,side,square):
    color="white" if side else "black"
    symbol=boards[-1].piece_at(square).symbol()
    # Trace the same attacker, even if another piece of that type is visible.
    # At promotion its new piece type begins. Undo castling rook displacement.
    for i in range(len(boards)-2,-1,-1):
        b=boards[i]
        move=b.parse_uci(frames[i+1]["move"])
        if move.to_square==square:
            if move.promotion:break
            square=move.from_square
        elif b.is_castling(move):
            kingside=move.to_square>move.from_square
            rook_end=move.from_square+(1 if kingside else -1)
            if square==rook_end:square=move.from_square+(3 if kingside else -4)
        assert b.piece_at(square).symbol()==symbol
        view=frames[i][color]
        if view[square]!="?":
            assert view[square]==symbol
            return dict(agePlies=len(boards)-2-i,square=chess.square_name(square))
    return None


def audit(folder):
    rows=[]
    manifest=json.loads((folder/"fixtures.json").read_bytes())
    for spec in manifest:
        file=folder/"match"/spec["id"]/"replay.json.gz"
        game=json.loads(gzip.decompress(file.read_bytes()))
        if game["reason"]!="King capturable" or game.get("failedSide"):continue
        frames=game["frames"]
        boards=[referee.FowBoard()]
        for frame in frames[1:]:
            board=boards[-1].copy(stack=False)
            board.push(board.parse_uci(frame["move"]))
            boards.append(board)
        end=boards[-1]
        side=not end.turn
        assert game["result"]==("0-1" if side else "1-0")
        attackers=list(end.attackers(not side,end.king(side)))
        assert attackers
        records=[dict(piece=end.piece_at(square).symbol(),location=chess.square_name(square),
                      lastSeen=last_seen(boards,frames,side,square)) for square in attackers]
        ages=[r["lastSeen"]["agePlies"] for r in records if r["lastSeen"] is not None]
        age=min(ages,default=None)
        bucket="visible" if age==0 else "oneToFour" if age and age<=4 else "older" if age else "neverSeen"
        rows.append(dict(id=spec["id"],loser="white" if side else "black",last=frames[-1]["move"],attackers=records,
                         alreadyAttacked=boards[-2].is_attacked_by(not side,boards[-2].king(side)),bucket=bucket))
    return dict(totalGames=len(manifest),terminalGames=len(rows),closestSighting=Counter(x["bucket"] for x in rows),
                alreadyAttacked=sum(x["alreadyAttacked"] for x in rows),games=rows)


if __name__=="__main__":
    folder=Path(sys.argv[1])
    with compute_slot("Audit prior visibility of terminal attackers"):
        report=audit(folder)
        dest=folder/"terminal-sightings.json"
        if dest.exists():assert json.loads(dest.read_bytes())==report
        else:dest.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps({k:v for k,v in report.items() if k!="games"}))

