"""Validate arena transcripts, then serialize private inputs separately from grading FENs."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.submission_composition.study import sha, read, save
from benchmarks.public_policy.collect_v2 import validate
from benchmarks.rc1_field_belief.collect import OUT as ARCHIVE, FIELD
from benchmarks.rc1_view_forecast.study import order
from benchmarks.obscuro_transfer.study import audit_frames

STUDY = "sketch5-submitted-v5-field-belief-2026-11-19-v1"
LOCAL = ROOT/"results/local-submitted-v5-field-belief-2026-11-19-v1"
SIDES = ("white","black")
PLANS = ROOT/"benchmarks/plans"


def prepare():
    manifest = read(ARCHIVE/"manifest.json")
    assert sha(FIELD/"standings.json")==manifest["standingsSha256"]
    teams = {t["id"]:t for t in read(FIELD/"standings.json")["players"][:20]}
    cases, labels = [], {}
    for meta in manifest["games"]:
        path = ROOT/meta["path"]
        assert sha(path)==meta["sha256"]
        g=read(path); validate(g,g,teams)
        side=meta["side"]; seat=SIDES.index(side); frames=g["frames"]
        assert g[side]=="Fogitos" and g[side+"Version"]==5 and len(frames)-1==meta["plies"]
        if g["reason"] in ("Bot stopped responding","Time forfeit"):
            g["failedSide"] = "white" if g["result"]=="0-1" else "black"
        audit_frames(g,None)
        failing = g.get("failedSide")==side
        last=len(frames)-1 if failing else max(t for t in range(seat,len(frames)-1,2))
        assert last%2==seat
        board=referee.FowBoard()
        for f in frames[1:last+1]:
            move=board.parse_uci(f["move"])
            assert move in referee.fow_moves(board)
            board.push(move)
        observed=frames[last][side]; actual=frames[last+1]["move"] if not failing else None
        acts={}
        for move in referee.fow_moves(board):
            board.push(move)
            king=board.king(not board.turn); attackers=board.attackers(board.turn,king)
            other=board.king(board.turn)
            acts[move.uci()]=dict(loses=bool(attackers),
                threatens=bool(other is not None and board.is_attacked_by(not board.turn,other)),
                attackers=[referee.chess.square_name(sq) for sq in attackers],
                hidden=all(observed[sq]=="?" for sq in attackers) if attackers else False)
            board.pop()
        keys=[(t, frames[t][side]) for t in range(last+1)]
        turns=[]
        for ply in range(seat,last+1,2):
            played=frames[ply+1]["move"] if ply<last else actual
            turns.append(dict(views=[v for _,v in keys[0 if ply==seat else ply-1:ply+1]],move=played))
        seeds=[int(order("fogitos-field-v5",g["id"],i)[:15],16) for i in range(3)]
        cases.append(dict(id=g["id"],side=side,seeds=seeds,turns=turns))
        labels[g["id"]]=dict(fen=board.fen(en_passant="fen",promoted=True),actions=acts,lastPly=last,
                            bank=frames[last]["clocks"][seat],actual=actual,**meta)
    assert len(cases)==len(labels)==50
    save(PLANS/(STUDY+"-private.json"),cases)
    save(PLANS/(STUDY+"-grade.json"),{name:v["fen"] for name,v in labels.items()})
    save(LOCAL/"labels.json",labels)


if __name__=="__main__":prepare()
