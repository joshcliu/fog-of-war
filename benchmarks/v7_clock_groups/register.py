"""Seal the clock-grouped challenger on fresh openings after its private replay gate."""
from pathlib import Path
import json
import random
import chess
from benchmarks.v7_hidden_mobility.register import ROOT,STUDY as FIRST,digest
HERE=Path(__file__).resolve().parent
SECOND="sketch5-v7-pressure-gate-2026-11-22-v1"
STUDY="sketch5-v7-clock-groups-2026-11-22-v1"

def register():
    offline=ROOT/"results/local-v7-grouped-filter-2026-11-22-v1/result.json"
    assert json.loads(offline.read_bytes())["passes"]
    def prior(name):return json.loads((ROOT/"benchmarks/plans"/(name+".json")).read_bytes())
    p=prior(FIRST)
    used={tuple(m) for prev in (p,prior(SECOND)) for m in prev["openings"]+prev["safetyOpenings"]}
    lines=[];rng=random.Random(319963053)
    while len(lines)<13:
        board=chess.Board();moves=[]
        for _ in range(4):
            choices=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                and (board.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            move=rng.choice(choices);board.push_uci(move);moves.append(move)
        if moves not in lines and tuple(moves) not in used:lines.append(moves)
    for file in ("register.py","field.py","patch_engine.py","grouped.inc","prototype.json"):
        path=HERE/file;p["hashes"][str(path.relative_to(ROOT))]=digest(path)
    p.update(id=STUDY,output="results/"+STUDY,openings=lines[1:],safetyOpenings=lines[:1],
             firstSeed=3199630001,safetySeed=3199620001,probeSeed=3199623009,bootstrapSeed=3199631443,
             question="Does sharing move generation between worlds that differ only in their draw counters preserve enough exact private support to earn points across opponents?",
             candidate=json.loads((HERE/"prototype.json").read_bytes())["implementation"],
             evaluation=p['evaluation'].replace('a changed move','activation of grouped enumeration'),
             offlineDiagnostic=digest(offline))
    dest=ROOT/"benchmarks/plans"/(STUDY+".json")
    if dest.exists():assert json.loads(dest.read_bytes())==p
    else:dest.write_text(json.dumps(p,indent=2,sort_keys=True)+"\n")
    print(STUDY)
if __name__=="__main__":register()
