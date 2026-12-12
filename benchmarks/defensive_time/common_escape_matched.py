"""Revised root identity check for private common-escape comparisons."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.defensive_time import common_escape as original
from benchmarks.defensive_time.common_escape import FowBoard, action_risk, fow_moves, observation, position_key, read


def score_case(args):
    case,origin=args
    folder=ROOT/case["folder"]
    ply=case["ply"]
    row=next(r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==ply)
    wire=read(origin/case["id"]/(case["side"]+"-private.json"))
    view=wire["observations"][-1]
    roots=row["roots"]
    assert 4<=len(roots)<=32
    # Preserve the engine sample weights even when two FENs have the same repetition key.
    distinct=len({position_key(FowBoard(fen)) for fen in roots})
    for fen in roots:
        b=FowBoard(fen)
        assert b.turn==(case["side"]=="white") and observation(b,b.turn)==view
        assert set(case["actions"]) <= {m.uci() for m in fow_moves(b)}
    info=[action_risk(roots,a) for a in case["actions"]]
    delta={name:info[0]["weights"][name]["loss"]-info[1]["weights"][name]["loss"]
           for name in ("uniform","attacking")}
    conflict=info[0]["weights"]["attacking"]["conflict"]-info[1]["weights"]["attacking"]["conflict"]
    return dict(index=case["index"],game=case["originGame"],ply=ply,moves=case["actions"],
                roots=len(roots),distinctRepetitionKeys=distinct,actions=info,gains=delta,conflictReduction=conflict,
                switch=min(delta.values())>=.03 and conflict>=.01)


if __name__=="__main__":
    with patch.object(original,"score_case",score_case):
        original.main(Path(sys.argv[1]))
