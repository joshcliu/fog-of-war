"""Predeclare an independent field for the target-specific response head."""
import gzip
import json
import random
import chess
import numpy as np
from benchmarks.v7_hidden_mobility.register import ROOT,digest
from benchmarks.v7_obscuro_response.build import HERE,PARENT
from benchmarks.v7_obscuro_response.study import predict,PLAN

STUDY="sketch5-v7-obscuro-response-field-2026-11-23-v1"
def save(path,obj):
    if path.exists():assert json.loads(path.read_bytes())==obj,path
    else:path.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")
def register():
    old=ROOT/"results/local-v7-obscuro-response-2026-11-23-v1"
    results=json.loads((old/"result.json").read_bytes())
    assert results["passes"] and digest(old/"models.json")==digest(HERE/"models.json")
    model=json.loads((HERE/"models.json").read_bytes())["obscuro"]
    rows=[]
    with gzip.open(old/"observations.jsonl.gz","rt") as stream:
        for line in stream:
            r=json.loads(line)
            if r["study"] in PLAN["train"] and (r["y"] or len(rows)<20):rows.append(r)
            if len(rows)==64:break
    assert len(rows)==64
    save(HERE/"parity.json",[dict(x=r["x"],p=float(predict(np.array(r["x"])[None,:],model)[0])) for r in rows])
    p=json.loads((PARENT/"protocol.json").read_bytes())
    folder=ROOT/"benchmarks/plans";dest=folder/(STUDY+".json")
    used=set()
    for path in folder.glob("*.json"):
        if path==dest:continue
        d=json.loads(path.read_bytes())
        if isinstance(d,dict):
            for key in ("openings","safetyOpenings"):
                for line in d.get(key,[]) or []:
                    if isinstance(line,list) and len(line)>=4 and all(isinstance(m,str) for m in line):used.add(tuple(line[:4]))
    rng=random.Random(3200401806);lines=[]
    while len(lines)<13:
        board=chess.Board();line=[]
        for _ in range(4):
            moves=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m) and
                board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP) and
                (board.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            m=rng.choice(moves);line.append(m);board.push_uci(m)
        if tuple(line) not in used and line not in lines:lines.append(line)
    receipt=json.loads((PARENT/"build.json").read_bytes())
    for path,hash in [(PARENT/"brain",receipt["brain"]),*((PARENT/"sources"/k,h) for k,h in receipt["sources"].items())]:
        assert digest(path)==hash
        p["remoteHashes"][str(path.relative_to(ROOT))]=hash
    for name in ("field.py","build.py","predictor-protocol.json","features.hpp","models.json","parity.json","register.py","study.py","probe.inc"):
        path=HERE/name;p["hashes"][str(path.relative_to(ROOT))]=digest(path)
    p.update(id=STUDY,output="results/"+STUDY,openings=lines[1:],safetyOpenings=lines[:1],
        firstSeed=3200400001,safetySeed=3200390001,probeSeed=3200394127,bootstrapSeed=3200408109,
        previousField=PARENT.name,
        variantNames=dict(ordinary="submitted v7",mobility="frozen Targeted Hidden Mobility",
                          threat="frozen Targeted Hidden Mobility plus generic hidden reply",
                          combined="Targeted Hidden Mobility plus learned Obscuro response probability"),
        candidate="Replace only the generic conditional hidden-loss probability in the combined player with the frozen 11-feature supervised predictor qualified on three archived cohorts. See predictor-protocol.json and models.json. Same candidate moves, root panel, thresholds, discount, clock and default-off. All four players use exact frozen binaries for their assigned modes. Candidate learns nothing from these match outcomes.",
        question="Does forecasting actual Obscuro mistakes improve the hidden attacks we select on Targeted Hidden Mobility, and do the gains transfer?",
        evaluation="384 fresh 180+2 strength games after 32 separate safety games. Twelve new matched four-ply openings, both seats, four rivals, four policies. Forfeits count. Safety requires contract, both default-off parities, zero forfeits and an activated decision. Primary contrast is the specialist vs ordinary across the equal-weight field. Report specialist vs mobility and generic combined across v7/v6, plus each rival, material and cost. Bootstrap complete opening blocks across all seats, rivals and policies.",
        selection="The specialist must pass the previous field's rules against ordinary, outscore targeted mobility AND generic combined on the two Obscuro relatives, and undergo independent replication before replacement.")
    save(dest,p)
    print(dest.name)
if __name__=="__main__":register()
