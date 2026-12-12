"""Audit both matched arms and grade final king exposures using the recorded board."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.v6_entry_chance.review import audit
from benchmarks.v6_common_action.playing import summarize


def verify(row, focal, enabled):
    if not focal:
        assert "commonAction" not in row
        return
    assert row["commonAction"] is enabled
    for key in ("pairedValueChanges","pairedBelowRoot"):
        assert 0<=row[key]<=row["pairedPublications"]
    if not enabled:
        assert row["pairedPublications"]==0


def final_position(folder, spec):
    side=spec["color"]
    game=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
    if spec["points"]!=0 or game["reason"]!="King capturable":
        return None
    frames=game["frames"]
    b=referee.FowBoard()
    for frame in frames[1:-1]:
        b.push_uci(frame["move"])
    seat=side=="white"
    assert b.turn==seat and referee.observation(b,seat)==frames[-2][side]
    view=frames[-2][side]
    safe=[]
    for move in referee.fow_moves(b):
        child=b.copy(stack=False);child.push(move)
        if not child.is_attacked_by(child.turn,child.king(seat)):
            safe.append(move.uci())
    material=sum(w*(len(b.pieces(k,seat))-len(b.pieces(k,not seat)))
                 for k,w in enumerate([0,1,3,3,5,9]) if k)
    king=b.king(seat); attacked_before=b.is_attacked_by(not seat,king)
    b.push_uci(frames[-1]["move"])
    attackers=list(b.attackers(not seat,b.king(seat)))
    assert attackers
    traces=list(map(json.loads,gzip.decompress((folder/(side+".jsonl.gz")).read_bytes()).splitlines()))
    last=next((r for r in traces if r["decision"]==(len(frames)-2)//2+1),{})
    if last:
        assert last["move"]==frames[-1]["move"]
    return dict(id=spec["id"],side=side,ply=len(frames)-1,move=frames[-1]["move"],materialBefore=material,
                attackedBefore=attacked_before,availableImmediateEscapes=safe,
                attackers=[chess.square_name(s) for s in attackers],allAttackersHidden=all(view[s]=="?" for s in attackers),
                source=last.get("decisionSource"),boards=last.get("positions"),
                expansions=last.get("expansions"),paired=last.get("pairedPublications"),bank=frames[-2]["clocks"][int(not seat)])


def run(folder):
    result=audit(folder,"paired",verify,summarize,("pairedPublications","pairedBelowRoot","pairedValueChanges"))
    cases={}
    for arm in ("control","paired"):
        rows=[]
        for dest in sorted((folder/"match").glob(arm+"-*")):
            spec=json.loads((dest/"score.json").read_bytes())
            data=final_position(dest,spec)
            if data: rows.append(data)
        cases[arm]=dict(cases=rows,kingLosses=len(rows),aheadMaterial=sum(r["materialBefore"]>0 for r in rows),
                        safeAlternatives=sum(bool(r["availableImmediateEscapes"]) for r in rows),
                        allAttackersHidden=sum(r["allAttackersHidden"] for r in rows),
                        sources=dict(Counter(r["source"] for r in rows)))
    result["terminalLossReview"]=cases
    return result

if __name__=="__main__":
    out=ROOT/"results/local-v6-common-action-2026-11-21-v1/linux-match-audit.json"
    result=run(Path(sys.argv[1]))
    with out.open("x") as f: print(json.dumps(result,indent=2),file=f)
    print(json.dumps(result["scores"]["match"]))
