"""Independently check material labels by counting each piece before and after the exchange."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.rc1_defense_hazard.study import opening,read_game
from benchmarks.paper_clock.study import sha,save


def material(b,side):
    return sum(v*(len(b.pieces(piece,side))-len(b.pieces(piece,not side)))
               for piece,v in ((chess.PAWN,1),(chess.KNIGHT,3),(chess.BISHOP,3),(chess.ROOK,5),(chess.QUEEN,9)))


def safe(b):
    return not b.is_attacked_by(b.turn,b.king(not b.turn))


def audit(g,s):
    assert sha(ROOT/g["path"])==g["sha256"]
    frames=read_game(ROOT/g["path"])["frames"]
    b=referee.FowBoard()
    for f in frames[1:s["ply"]+1]:b.push_uci(f["move"])
    side=b.turn;sq=chess.parse_square(s["victim"]);victim=b.piece_at(sq)
    assert frames[s["ply"]+1]["move"]==s["acted"]
    m0=material(b,side)
    prev=set(b.pieces(victim.piece_type,side))
    b.push_uci(s["acted"])
    if sq not in b.pieces(victim.piece_type,side):
        new_squares=set(b.pieces(victim.piece_type,side))-prev
        # Only the victim moves, or a castle moves the selected rook.
        assert len(new_squares)==1
        sq=new_squares.pop()
    opts={}
    for a in referee.fow_moves(b):
        if a.to_square!=sq:continue
        b.push(a)
        if safe(b):
            balances=[material(b,side)]
            for defense in referee.fow_moves(b):
                if defense.to_square!=sq:continue
                b.push(defense)
                if safe(b):balances.append(material(b,side))
                b.pop()
            net=m0-max(balances)
            if net>=3:opts[a.uci()]=net
        b.pop()
    assert opts==s["availableCaptures"] and int(bool(opts))==s["outcome"]
    assert s["actualReply"]==(frames[s["ply"]+2]["move"] if len(frames)>s["ply"]+2 else None)
    if s["actualReply"]:assert s["realized"]==(s["actualReply"] in opts)


def main(out):
    report=json.loads((out/"summary.json").read_text())
    assert sha(out/"observations.jsonl")==report["hashes"]["observations.jsonl"]
    games=[json.loads(l) for l in (out/"observations.jsonl").read_text().splitlines()]
    assert len({g["opening"] for g in games})==len(games)
    groups=defaultdict(list); counts=defaultdict(Counter)
    for g in games:
        assert len(g["samples"])+sum(g["censored"].values())==g["examined"]
        for s in g["samples"]:
            flag=s["features"][-1]
            groups[g["split"],flag,s["outcome"]].append((g,s))
            c=counts[g["split"],"visible" if flag else "hidden"]
            c["events"]+=1;c["offered"]+=s["outcome"]
            if s["outcome"] and s["actualReply"]:
                c["offersWithReply"]+=1;c["taken"]+=int(s["realized"])
    audited=[]
    for key,rows in sorted(groups.items()):
        rows.sort(key=lambda t:hashlib.sha256(f'material-label-check/{t[0]["id"]}/{t[1]["ply"]}'.encode()).digest())
        for g,s in rows[:4]:
            audit(g,s);audited.append([g["id"],s["ply"],key])
    assert all(dict(count)==report["panels"][split]["counts"][visibility] for (split,visibility),count in counts.items())
    save(out/"audit.json",dict(crossChecked=len(audited),locations=audited,allAggregateCountsMatched=True,
                               script=sha(Path(__file__)),report=sha(out/"summary.json")))
    print("Verified",len(audited),"exchange labels and all aggregate counts.")

if __name__=="__main__":main(Path(sys.argv[1]).resolve())
