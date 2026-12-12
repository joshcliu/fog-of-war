"""Keep native relative weights; give unrepresented king squares a singleton mass estimate."""
from collections import Counter
import chess
from referee import FowBoard, observation
from benchmarks.private_danger.king_filter import NEIGHBORS
from benchmarks.private_danger.predict import proposals


def distribution(row, tracker):
    snap=row.get("snapshot") or {}
    if (not row["roots"] or row["source"]!="search" or
            (snap.get("endpoint"),snap.get("digest"))!=(row["endpoint"],row["digest"])):
        return None
    counts=Counter()
    for fen in row["roots"]:
        board=FowBoard(fen)
        king=board.king(not tracker.white)
        if (king is None or board.turn!=tracker.white or observation(board,board.turn)!=tracker.view
                or king not in tracker.mass):
            return None
        counts[king]+=1
    n=sum(counts.values())
    native={s:v/n for s,v in counts.items()}
    missing={s:p for s,p in tracker.mass.items() if s not in native}
    weight=sum(v==1 for v in counts.values())/n
    exact=(snap["coverage"]=="exact" and not row["truncated"] and not row["droppedContinuations"]
           and len(set(row["roots"]))==row["currentWorlds"]==snap["size"])
    if exact or not missing:
        return native,native,0.,{}
    total=sum(missing.values())
    missing={s:p/total for s,p in missing.items()}
    combined={s:p*(1-weight) for s,p in native.items()}
    combined.update({s:p*weight for s,p in missing.items()})
    return native,combined,weight,missing


def choose(row, tracker, weight, missing):
    native=proposals(row)
    if len(native)<2 or not weight:
        return None
    g=row["kingGuard"]
    orig=native[0]
    moves=[m for m in native if g["values"][m]>=g["values"][orig]-.08]
    scores={}
    for m in moves:
        src,dst=chess.parse_square(m[:2]),chess.parse_square(m[2:4])
        king=tracker.view.index("K" if tracker.white else "k")
        if src==king:
            king=dst
        qm=sum(missing.get(s,0.) for s in NEIGHBORS[king])
        n,h=g["counts"][m]
        raw=h/n
        extra=weight*max(0.,qm-raw)
        scores[m]=(raw+extra,extra)
    alternatives=[m for m in moves[1:] if scores[orig][0]-scores[m][0]>=.04 and scores[orig][1]-scores[m][1]>=.04]
    if not alternatives:
        return None
    best=min(alternatives,key=lambda m:(scores[m][0],-g["values"][m],m))
    return orig,best,scores
