"""Audit match receipts including failures that stop the official promotion gate."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard,fow_moves,observation

ID="sketch5-compiled-small-pool-2026-11-14-rc1"

def review():
    d=ROOT/"results"/ID
    p=read(d/"protocol.json")
    assert read(d/"terminal.json") and read(d/"inputs-before.json")==read(d/"inputs-after.json")
    assert sha(ROOT/p["archive"])==p["archiveSha256"]
    totals=defaultdict(Counter)
    details=[]
    losses=[]
    for g in p["games"]:
        base=d/g["id"]/"game"
        group=totals[g["stage"]+"/"+g["opponent"]]
        if not (base/"summary.json").exists():
            group["missingResults"]+=1
            continue
        s=read(base/"summary.json")
        rep=read(base/"replay.json")
        assert s["failure"]==rep.get("failedSide") and s["result"]==rep["result"]
        assert s["score"]==(.5 if s["result"]=="1/2-1/2" else float(s["result"]==("1-0" if g["color"]=="white" else "0-1")))
        group.update(games=1,points=s["score"])
        group[{0:"losses",.5:"draws",1:"wins"}[s["score"]]]+=1
        if s["failure"]:
            group["candidateForfeits" if s["failure"]==g["color"] else "opponentForfeits"]+=1
            details.append(dict(game=g["id"],failure=s["failure"],reason=s["reason"],plies=s["plies"]))
            continue
        audited=base/"audit.json"
        if not audited.exists() or not read(audited)["passed"]:
            group["auditFailures"]+=1
            details.append(dict(game=g["id"],failure="audit",reason=read(base/"audit-failure.json") if (base/"audit-failure.json").exists() else "missing"))
        group.update(nonforfeitGames=1,nonforfeitPoints=s["score"])
        assert read(base/"candidate.launch.json")["candidate"]=="Fogitos Compiled Small Pool RC1"
        metrics={r["ply"]:r for r in map(json.loads,(base/"candidate.jsonl").read_text().splitlines())}
        board=FowBoard()
        frames=rep["frames"]
        widened=0
        for f,nxt in zip(frames,frames[1:]):
            legal={a.uci() for a in fow_moves(board)}
            assert nxt["move"] in legal
            if board.turn==(g["color"]=="white"):
                row=metrics.pop(f["ply"])
                assert f[g["color"]]==observation(board,board.turn) and row["move"]==nxt["move"]
                group["turns"]+=1
                group["emergency"]+=row["source"]=="emergency"
                if width:=row.get("smallPool"):
                    assert 33<=width["requested"]<=64 and width["requested"]==row["snapshot"]["size"]
                    if row["source"]=="search":
                        assert width["requested"]==len(set(row["roots"])) and row["iterations"]>0
                        widened+=1
                if s["score"]==0 and nxt["ply"]==s["plies"]:
                    alternatives=[m for m in sorted(legal) if not exposed(board,m)]
                    risk=(row.get("kingGuard") or {}).get("counts",{}).get(row["move"])
                    losses.append(dict(game=g["id"],ply=f["ply"],move=row["move"],pool=row["currentWorlds"],source=row["source"],
                                       widened=bool(width),sampledRisk=risk,actualSafeMoves=alternatives))
            board.push_uci(nxt["move"])
        assert not metrics
        group.update(widenedTurns=widened,gamesWithWidening=int(widened>0))
    save(d/"independent-review.json",dict(groups=totals,failures=details,terminalCandidateLosses=losses,
                                          passed=bool((d/"mechanism.json").exists() and read(d/"mechanism.json")["passed"])))
if __name__=="__main__":
    with compute_slot("check all compiled small-pool replays, including startup failures"):
        review()
