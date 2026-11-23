"""Score major-piece offers to the opposing king in every cached eligible v7 game."""
from collections import Counter
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee

def offers(game):
    b=referee.FowBoard()
    rows=[]
    frames=game["frames"]
    for i,f in enumerate(frames[1:-1],1):
        m=b.parse_uci(f["move"])
        kind=b.piece_type_at(m.from_square)
        b.push(m)
        receiver=b.turn
        target=m.to_square
        king=b.king(receiver)
        if (kind not in (chess.QUEEN,chess.ROOK) or king is None or
                chess.square_distance(king,target)!=1 or b.king(not receiver) is None):continue
        take=chess.Move(king,target)
        if take not in referee.fow_moves(b):continue
        view=f["white" if receiver else "black"]
        b.push(take)
        guards=list(b.attackers(b.turn,target))
        b.pop()
        safe=[]
        if guards:
            for move in referee.fow_moves(b):
                b.push(move)
                if not b.is_attacked_by(b.turn,b.king(not b.turn)):safe.append(move.uci())
                b.pop()
        rows.append(dict(game=game["id"],ply=i,offer=m.uci(),offered=chess.piece_symbol(kind),target=chess.square_name(target),
                         receiver=game["white" if receiver else "black"],accepted=frames[i+1]["move"]==take.uci(),
                         defense="unprotected" if not guards else "seen" if any(view[sq]!="?" for sq in guards) else "hidden",
                         safeAlternatives=len(safe) if guards else None))
    return rows

if __name__=="__main__":
    base=ROOT/"results/arena-v7-material-2026-11-22"
    roster=json.loads((base/"roster.json").read_text())["eligible"]
    rows=[r for gid in roster for r in offers(json.loads((base/"replays"/(gid+".json")).read_text()))]
    agg={}
    for side in ("Fogitos","field"):
        for key in ("hidden","seen","unprotected"):
            group=[r for r in rows if (r["receiver"]=="Fogitos")==(side=="Fogitos") and r["defense"]==key]
            counts=Counter((r["accepted"],bool(r["safeAlternatives"])) for r in group)
            agg[side+"-"+key]=dict(offers=len(group),games=len({r["game"] for r in group}),accepted=sum(r["accepted"] for r in group),
               acceptedDespiteEscape=counts[True,True] if key!="unprotected" else None)
    dest=ROOT/"results/local-v7-major-offers-2026-11-22.json"
    dest.write_text(json.dumps(dict(games=len(roster),summary=agg,offers=rows),indent=2)+"\n")
    print(len(roster),agg)
