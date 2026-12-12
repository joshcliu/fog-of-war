"""Reconstruct all game results and classify the actual last decision and native alternative."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,observation,fow_moves,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read,save,sha

NAME="sketch5-on-policy-distilled-games-2026-11-16-v1"
VALUES=(0,1,3,3,5,9,0)


def review(root,game):
    folder=root/game["id"]/"game"
    score=read(folder/"score.json")
    replay=read(folder/"replay.json")
    checked=read(folder/"audit.json")
    assert score["game"]==game and not replay["warnings"] and not replay.get("failedSide")
    rows=[json.loads(s) for s in (folder/"actor.jsonl").open()]
    actual_white=game["white"]
    color="white" if actual_white else "black"
    frames=replay["frames"]
    assert checked["plies"]==len(frames)-1
    moves=[row["move"] for row in rows]
    events=[e["text"] for e in replay["protocol"]["events"] if e["side"]==color]
    assert [e[5:] for e in events if e.startswith("move ") ]==moves
    observed=[e for e in events if len(e)==64 and set(e)<=set("?-pnbrqkPNBRQK")]
    expected=list(range(int(not actual_white),len(frames)-1,2))
    assert observed==([f[color] for f in frames[:expected[-1]+1]] if expected else [])
    b=FowBoard();reps=Counter({position_key(b):1})
    compared=Counter()
    last={}
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        view=observation(b,actual_white)
        assert view==before[color] and outcome(b,reps) is None
        move=chess.Move.from_uci(after["move"])
        idx=int(not b.turn)
        spent=before["clocks"][idx]+2.-after["clocks"][idx]
        assert -2e-6<=spent<before["clocks"][idx] and before["clocks"][1-idx]==after["clocks"][1-idx]
        legal=list(fow_moves(b));assert move in legal
        if b.turn==actual_white:
            row=rows[ply//2]
            assert row["move"]==move.uci()
            note=row.get("learnedWorldSearch") or {}
            alt=note.get("original")
            if alt is not None:
                comparison=chess.Move.from_uci(alt)
                assert comparison in legal
                if comparison!=move:
                    exposed=targets(b,[comparison,move]).astype(int).tolist()
                    compared["changes"]+=1
                    compared["introducedImmediateLoss"]+=int(exposed==[0,1])
                    compared["avoidedImmediateLoss"]+=int(exposed==[1,0])
            if ply==len(frames)-2 and score["points"]==0:
                dangers=targets(b,legal).astype(bool)
                guard=row.get("kingGuard") or {}
                counts=guard.get("counts",{}).get(move.uci()) if guard.get("completed") else None
                material=sum(VALUES[p.piece_type]*(1 if p.color==b.turn else -1) for p in b.piece_map().values())
                last=dict(ply=ply,move=move.uci(),material=material,legal=len(legal),
                          safeMoves=[m.uci() for m,d in zip(legal,dangers) if not d],worlds=row.get("currentWorlds"),
                          source=row.get("source","private-policy"),mode=note.get("mode"),native=alt,
                          nativeSurvives=bool(not dangers[legal.index(chess.Move.from_uci(alt))]) if alt else None,
                          sampledDanger=counts,secondsRemaining=before["clocks"][idx],view=view)
        b.push(move);reps[position_key(b)]+=1
    assert outcome(b,reps)==(replay["result"],replay["reason"])
    points={"1-0":float(actual_white),"0-1":float(not actual_white),"1/2-1/2":.5}[replay["result"]]
    assert points==score["points"]
    if points==0 and replay["reason"]=="King capturable":
        assert last
        king=b.king(actual_white)
        last["attackers"]=[dict(square=chess.square_name(s),piece=b.piece_at(s).symbol(),hidden=last["view"][s]=="?") for s in b.attackers(b.turn,king)]
        assert last["attackers"]
    return dict(id=game["id"],arm=game["arm"],opponent=game["opponent"],points=points,reason=replay["reason"],
                plies=len(frames)-1,comparisons=compared,last=last)


def main():
    root=ROOT/"results"/NAME
    plan=read(root/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(NAME+".json"))
    summary=read(root/"review.json")
    assert read(ROOT/"results/remote-jobs"/NAME/"state.json")["exitCode"]==0
    with compute_slot("check every distilled-player replay and inspect final private decisions"):
        out=ROOT/"results/local-distilled-whole-game-review-2026-11-16-v1"
        out.mkdir(exist_ok=False)
        rows=[review(root,g) for g in plan["games"]]
        save(out/"games.json",rows)
        table=defaultdict(Counter);losses=defaultdict(Counter)
        for row in rows:
            arm=row["arm"];table[row["opponent"]][arm]+=row["points"]
            losses[arm].update(row["comparisons"])
            f=row["last"]
            if not f:
                continue
            counts=f["sampledDanger"]
            losses[arm].update(dict(terminalLosses=1,materialLead3=int(f["material"]>=3),survivalPossible=int(bool(f["safeMoves"])),
                                    nonemptyBelief=int((f["worlds"] or 0)>0),nativeWouldSurvive=int(f["nativeSurvives"] is True),
                                    guardEvaluatedMove=int(bool(counts and counts[0]>0)),positiveSampleDanger=int(bool(counts and counts[1]>0)),
                                    allAttackersHidden=int(bool(f.get("attackers")) and all(a["hidden"] for a in f["attackers"]))))
        assert all(dict(t)==summary["scores"][opp]["points"] for opp,t in table.items())
        result=dict(points=table,lossFindings=losses,verifiedGames=len(rows),verifiedPlies=sum(r["plies"] for r in rows),
                    gamesSha256=sha(out/"games.json"),remoteSummarySha256=sha(root/"review.json"))
        save(out/"review.json",result)
        print(json.dumps(result))


if __name__=="__main__":
    main()
