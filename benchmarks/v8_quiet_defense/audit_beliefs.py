"""Independently enumerate Black's private boards at each completed prospective fork."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter"),str(ROOT/"agent")]
import chess
import referee
from reference.native import NativeBelief


def participation(out, rows):
    counts=Counter()
    terminal=Counter()
    for r in rows:
        folder=out/"forks"/str(r["index"])
        with gzip.open(folder/("prefix.json.gz" if r["enrolled"] else "unforked.json.gz")) as f:
            g=json.load(f)
        turns=list(g["trace"])
        if r["enrolled"]:
            choice=json.loads((folder/"choice.json").read_text())
            turns.append(dict(choice["decision"],side="black",ply=choice["ply"]))
        for i,t in enumerate(turns):
            if t["side"]!="black" or t["ply"]<5:
                continue
            if "defenseProbe" in t:
                label="examined"
            elif t["decisionSource"]!="search":
                label="non-search decision"
            elif t.get("overflowUpdates") or t.get("approximateBelief") or t.get("reserveSuccesses"):
                label="prior compression or recovery"
            elif t["positions"]>1024:
                label="complete belief above 1024"
            elif t["positions"]<2:
                label="fewer than two boards"
            else:
                label="clock or worker availability"
            counts[label]+=1
            if (i==len(turns)-1 and not r["enrolled"] and
                    r["outcome"]["reason"]=="King capturable" and r["outcome"]["result"]=="1-0"):
                terminal[t.get("defenseProbe",{}).get("status",label)]+=1
    return dict(blackDecisionsBeforeFirstFork=counts,unforkedBlackTerminalLossesFromPly5=terminal)


def check(item):
    row, folder, library=item
    with gzip.open(folder/"prefix.json.gz") as f:
        prefix=json.load(f)
    decision=json.loads((folder/"choice.json").read_text())["decision"]
    evidence=decision["defenseProbe"]
    native=chess.Move.from_uci(row["moves"]["native"])
    defense=chess.Move.from_uci(row["moves"]["defense"])
    source=int(evidence["commonSquare"])
    kind=int(evidence["commonPiece"])+1
    belief=NativeBelief(False,4_000_000,library)
    try:
        for ply,frame in enumerate(prefix["frames"]):
            belief.observe(frame["black"])
            if ply%2 and ply<len(prefix["trace"]):
                own=prefix["trace"][ply]
                if own.get("decisionSource") in ("prefix","search"):
                    assert own["positions"]==len(belief.positions)
                belief.record_move(chess.Move.from_uci(own["move"]))
        assert len(belief.positions)==evidence["panel"] and frame["black"][source]=="?"
        dangers=common=0
        for board in belief.positions.values():
            legal=set(referee.fow_moves(board))
            assert native in legal and defense in legal
            board.push(native)
            attackers=board.attackers(chess.WHITE,board.king(chess.BLACK))
            dangers+=bool(attackers)
            common+=source in attackers and board.piece_type_at(source)==kind
            board.pop()
            assert not board.is_capture(defense) and not defense.promotion
            board.push(defense)
            assert not board.is_attacked_by(chess.WHITE,board.king(chess.BLACK))
            assert not board.is_attacked_by(chess.BLACK,board.king(chess.WHITE))
        assert dangers==evidence["risk"] and common==evidence["commonBoards"]
        return dict(index=row["index"],boards=len(belief.positions),risk=dangers,common=common,
                    attacker=chess.piece_symbol(kind)+chess.square_name(source),defense=row["moves"]["defense"])
    finally:
        belief.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("results",type=Path)
    p.add_argument("library",type=Path)
    args=p.parse_args()
    rows=[json.loads(line) for line in (args.results/"forks-closed.jsonl").read_text().splitlines()]
    tasks=[(r["row"],args.results/"forks"/str(r["row"]["index"]),args.library)
           for r in rows if r["ok"] and r["row"]["enrolled"]]
    with ProcessPoolExecutor(max_workers=2) as pool:
        receipts=list(pool.map(check,tasks))
    print(json.dumps(dict(verified=len(receipts),boardsChecked=sum(r["boards"] for r in receipts),
                          decisions=sorted(receipts,key=lambda r:r["index"]),
                          **participation(args.results,[r["row"] for r in rows if r["ok"]])),indent=2))
