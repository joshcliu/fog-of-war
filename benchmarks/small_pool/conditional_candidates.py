"""Inspect the frozen release's action table when exactly 33 to 64 boards were available."""
from pathlib import Path
from collections import Counter, defaultdict
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation, fow_moves, position_key
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot
import chess

STUDY="sketch5-submission-composition-2026-11-13-v1"


def main():
    cases=[]
    for folder in sorted((ROOT/"results"/STUDY).glob("population-*/game")):
        spec=read(folder/"summary.json")
        assert read(folder/"audit.json")["passed"] and spec["failure"] is None
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        frames=read(folder/"replay.json")["frames"]
        b=FowBoard()
        for frame,next_frame in zip(frames,frames[1:]):
            row=rows.get(frame["ply"])
            snap=(row or {}).get("snapshot") or {}
            if row and row["source"]=="search" and snap.get("coverage")=="exact" and 32<snap["size"]<=64:
                assert b.turn==(spec["color"]=="white") and observation(b,b.turn)==frame[spec["color"]]
                guard=row["kingGuard"]
                assert row["move"]==next_frame["move"] and guard["completed"]
                roots=[FowBoard(f) for f in row["roots"]]
                fields=dict(ply=frame["ply"],op=spec["opponent"],game=spec["id"],worlds=snap["size"],roots=len(roots),
                            actualAmongRoots=any(position_key(state)==position_key(b) for state in roots),
                            permitsCapture=exposed(b,row["move"]),scanned=guard["worlds"],move=row["move"],
                            dropped=row["droppedContinuations"],guardMatches={},example=None)
                for move,(count,lost) in guard["counts"].items():
                    if not count or count!=snap["size"]:continue
                    if chess.Move.from_uci(move) not in fow_moves(b):continue
                    small=sum(exposed(state,move) for state in roots)
                    fields["guardMatches"][move]=dict(rootLoss=small,fullLoss=lost,actualLoss=exposed(b,move))
                    if lost and not small and fields["example"] is None:
                        fields["example"]=move
                cases.append(fields)
            b.push_uci(next_frame["move"])
    omitted=[r for r in cases if any(s["fullLoss"] and not s["rootLoss"] for s in r["guardMatches"].values())]
    saved_danger=[(r,m) for r in cases for m,s in r["guardMatches"].items() if s["actualLoss"] and s["fullLoss"] and not s["rootLoss"]]
    result=dict(turns=len(cases),games=len(set(r["game"] for r in cases)),omittedBoards=sum(r["worlds"]-r["roots"] for r in cases),
                trueBoardMissing=sum(not r["actualAmongRoots"] for r in cases),playedImmediateLoss=sum(r["permitsCapture"] for r in cases),
                turnsWithRiskMiss=sum(bool(r["example"]) for r in cases),distinctGamesWithRiskMiss=len({r["game"] for r in omitted}),
                unrepresentedActualDangerActions=len(saved_danger),
                examples=[dict(game=r["game"],ply=r["ply"],move=m,worlds=r["worlds"],counts=r["guardMatches"][m])
                          for r,m in saved_danger[:12]],data=cases)
    save(ROOT/"results/complete-small-pool-development.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("data","examples")}))


if __name__=="__main__":
    with compute_slot("audit small-pool root support on released-policy traces"):
        main()
