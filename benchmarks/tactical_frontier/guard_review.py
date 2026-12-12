"""Inspect final material overrides on exact private beliefs in finished matches."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha


def prospect(row):
    if not row.get("enumerationComplete") or row.get("truncated") or row["error"]:
        return None
    guard=row.get("kingGuard") or {}
    if (not guard.get("completed") or (guard["digest"],guard["endpoint"])!=(row["digest"],row["endpoint"]) or
        not row["currentWorlds"] or guard["worlds"]!=row["currentWorlds"]):
        return None
    for stage in reversed(row["guards"]):
        if stage["name"]!="_catastrophe_prune" or not stage["completed"]:
            continue
        a,b=stage["input"],stage["output"]
        if a==b or b!=row["move"]:
            return None
        counts,values=guard["counts"],guard["values"]
        if a not in counts or b not in counts or a not in values or b not in values:
            return None
        if counts[a][0]!=guard["worlds"] or counts[b][0]!=guard["worlds"]:
            return None
        return dict(original=a,played=b,worlds=guard["worlds"],originalRisk=counts[a][1],playedRisk=counts[b][1],
                    originalValue=values[a],playedValue=values[b])
    return None


def run(plan, target=None):
    out=ROOT/plan["output"]
    official=read(out/"independent-review.json")
    accepted=defaultdict(Counter)
    events=[]
    games=0
    for spec in plan["games"]:
        if spec["stage"]!="population":
            continue
        g=out/spec["arm"]/spec["id"]/"game"
        if not (g/"activation.json").exists():
            continue
        games+=1
        frames=read(g/"replay.json")["frames"]
        rows=metrics(g/"candidate.jsonl")
        cell=accepted[spec["arm"]+"/"+spec["opponent"]]
        cell["decisions"]+=len(rows)
        proposals=[(row["ply"],x) for row in rows if (x:=prospect(row))]
        board=FowBoard();prev=0
        for ply,item in proposals:
            for f in frames[prev+1:ply+1]:
                board.push_uci(f["move"])
            prev=ply
            assert board.turn==(spec["color"]=="white") and observation(board,board.turn)==frames[ply][spec["color"]]
            assert item["played"]==frames[ply+1]["move"]
            original,played=map(chess.Move.from_uci,(item["original"],item["played"]))
            assert original in fow_moves(board) and played in fow_moves(board)
            a,b=(danger(board,m,board.turn) for m in (original,played))
            cell["completeMaterialOverrides"]+=1
            if item["originalRisk"]<item["playedRisk"] and item["originalValue"]>item["playedValue"]:
                cell["overridesWorseOnBothMeasures"]+=1
                cell["originalSurvivesPlayedLoses"]+=b and not a
                cell["originalLosesPlayedSurvives"]+=a and not b
                events.append(dict(game=spec["id"],ply=ply,originalActuallyExposed=bool(a),
                                   playedActuallyExposed=bool(b),**item))
    report=dict(audit=sha(out/"independent-review.json"),auditedGames=official.get("completed",official.get("games")),
                normalGamesExamined=games,cells=accepted,events=events)
    target=target or out/"material-override-audit.json"
    if target.exists(): assert read(target)==report
    else:save(target,report)
    print(json.dumps(accepted))


if __name__=="__main__":
    with compute_slot("inspect material overrides against complete private king-risk tables"):
        run(read(Path(sys.argv[1])),Path(sys.argv[2]) if len(sys.argv)>2 else None)
