"""Check recorded live root changes and identify concrete terminal decisions."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
import chess

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-king-balanced-roots-2026-11-14-rc2"
BASE=ROOT/"results"/ID


def audit():
    plan=read(BASE/"protocol.json")
    gate=read(BASE/"gate.json")
    assert gate["completed"] and not read(BASE/"terminal.json")["failed"]
    assert plan["archiveSha256"]==sha(ROOT/plan["archive"])
    wins_losses={}
    groups={}
    checks={}
    for game in plan["games"]:
        folder=BASE/game["id"]/"game"
        assert read(folder/"audit.json")["passed"] and read(folder/"candidate.launch.json")["candidate"]=="Fogitos King Balanced Roots RC2"
        result=read(folder/"summary.json")
        assert result["failure"] is None
        rows=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
        frames=read(folder/"replay.json")["frames"]
        white=game["color"]=="white"
        states={}
        board=FowBoard()
        evidence=[]
        examples=[]
        for ply,f in enumerate(frames):
            assert f["ply"]==ply and f[game["color"]]==observation(board,white)
            if (board.turn==white and ply<len(frames)-1):
                states[ply]=(board.fen(en_passant="fen"),f[game["color"]])
            if ply<len(frames)-1:
                board.push_uci(frames[ply+1]["move"])
        assert len(states)==len(rows)
        for r in rows:
            ply=r["ply"]
            assert frames[ply+1]["move"]==r["move"]
            proposal=r.get("kingRootBalance")
            if proposal:
                assert proposal["originalCount"]==32 and r["currentWorlds"]>=64
                if proposal["applied"]:
                    assert proposal["reason"]=="equal-inclusion search roots"
                    assert 64<=proposal["pool"]<=256 and proposal["pool"]%32==0
                    assert 2<=proposal["squareCount"]<=64 and proposal["seconds"]<=.012
                    if r["source"]=="search" and r["roots"]:
                        assert len(r["roots"])==32 and len(set(r["roots"]))==32
                    evidence.append(ply)
        key=game["stage"]+"/"+game["opponent"]
        g=groups.setdefault(key,dict(turns=0,applied=0,opportunities=0,affectedGames=0,zeroBelief=0,emergency=0,
                                     seconds=[],points=0,games=0,families={},causes=Counter()))
        g["turns"]+=len(rows)
        g["applied"]+=len(evidence)
        g["opportunities"]+=sum(bool(r.get("kingRootBalance")) for r in rows)
        g["affectedGames"]+=bool(evidence)
        g["zeroBelief"]+=sum(r["currentWorlds"]==0 for r in rows)
        g["emergency"]+=sum(r["source"]=="emergency" for r in rows)
        g["seconds"].extend(r["kingRootBalance"]["seconds"] for r in rows if (r.get("kingRootBalance") or {}).get("seconds") is not None)
        g["points"]+=result["score"]
        g["games"]+=1
        g["families"].setdefault(game["seed"],[]).append(result["score"])
        if game["stage"]=="population" and result["score"] in (0,1):
            r=rows[-1]
            fen,view=states[r["ply"]]
            pos=FowBoard(fen)
            before=pos.copy()
            pos.push_uci(r["move"])
            king=pos.king(white)
            attackers=list(pos.attackers(not white,king)) if king is not None else []
            actual=frames[r["ply"]+2]["move"] if r["ply"]+2<len(frames) else None
            captures=bool(result["score"]==0 and result["reason"]=="King capturable"
                          and r["ply"]+2==len(frames) and attackers)
            guard=r.get("kingGuard") or {}
            native=guard.get("counts",{}).get(r["move"])
            safe=[]
            if captures:
                for uci in (guard.get("counts") or {}):
                    trial=before.copy()
                    trial.push_uci(uci)
                    h=trial.king(white)
                    if trial.king(not white) is None or not trial.is_attacked_by(not white,h):
                        safe.append(uci)
            if result["score"]==0:
                g["causes"]["endedKingCapturable"]+=captures
                g["causes"]["lastRootChanged"]+=r["ply"] in evidence
                g["causes"]["lastNativeScanWarned"]+=bool(captures and native and native[1]>0)
                g["causes"]["lastEmergency"]+=r["source"]=="emergency"
                if captures:
                    g["causes"]["lastHadActualEscapeInGuard"]+=bool(safe)
                    for piece in {pos.piece_at(s).symbol().lower() for s in attackers}:
                        g["causes"]["terminalAttacker_"+piece]+=1
            role=key+("/win" if result["score"] else "/loss")
            wins_losses.setdefault(role,[]).append(dict(game=game["id"],ply=r["ply"],move=r["move"],actualReply=actual,
                kingCapturable=captures,source=r["source"],currentWorlds=r["currentWorlds"],kingRisk=native,
                visibleAttackers=[chess.square_name(s) for s in attackers if view[s]!="?"],
                hiddenAttackers=[chess.square_name(s) for s in attackers if view[s]=="?"],privateView=view,
                safeActionsAfterTheFact=safe,balancedLast=r["ply"] in evidence,replay=str((folder/"replay.json").relative_to(ROOT))))
        checks[game["id"]]=dict(replay=sha(folder/"replay.json"),trace=sha(folder/"candidate.jsonl"),appliedPlies=evidence)
    for key,g in groups.items():
        seconds=g.pop("seconds")
        if seconds:g["sampleP95Ms"]=float(np.quantile(seconds,.95)*1000)
        families=np.array([np.mean(pair) for pair in g.pop("families").values()])
        g["paired95ScoreRate"]=np.quantile(np.random.default_rng(114410001).choice(families,size=(10000,len(families))).mean(axis=1),[.025,.975]).tolist()
        if key.startswith("population/"):
            assert g["points"]==gate["results"][key.split("/")[1]]["points"]
    passed=all(g["points"]>=15 and g["applied"]>0 for key,g in groups.items() if key.startswith("population/"))
    out=dict(games=len(checks),archiveSha256=plan["archiveSha256"],results=groups,screenPassed=passed,
             terminalExamples=wins_losses,forfeits=0,files=checks)
    save(ROOT/"results/private-balanced-roots-rc2-audit.json",out)
    print(json.dumps(groups))


if __name__=="__main__":
    with compute_slot("audit Fogitos king-balanced root strength games"):
        audit()
