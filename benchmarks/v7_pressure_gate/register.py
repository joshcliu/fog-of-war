"""Predeclare the targeted field, expected native probabilities and train-only parameters."""
from pathlib import Path
import gzip
import json
import random
import chess
from benchmarks.v7_hidden_mobility.register import ROOT, digest, STUDY as FIRST
from benchmarks.v7_hidden_mobility.forecast import features, predict
import numpy as np

HERE=Path(__file__).resolve().parent
STUDY="sketch5-v7-pressure-gate-2026-11-22-v1"
def register():
    archived=ROOT/"results/local-v7-pressure-forecast-2026-11-22-v1"
    assert json.loads((archived/"result.json").read_text())["passes"]
    assert digest(archived/"models.json")==digest(HERE/"models.json")
    model=json.loads((HERE/"models.json").read_text())["rich"]
    train=ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1/match"
    cases=[]
    for fixture in sorted(train.glob("*/replay.json.gz"))[:6]:
        with gzip.open(fixture,"rt") as stream: frames=json.load(stream)["frames"]
        for seat,color in enumerate(("white","black")):
            turns=[]; prior=[]
            with gzip.open(fixture.parent/(color+".jsonl.gz"),"rt") as stream:
                for i,line in enumerate(stream):
                    row=json.loads(line)
                    ply=2*i+seat
                    if ply>=len(frames) or i>=40: break
                    view=frames[ply][color]
                    before=[frames[ply-1][color]] if ply else []
                    if before: prior.append((before[0],view))
                    pos=row.get("positions",0)
                    p=float(predict(model,np.asarray(features(view,prior,seat==0,i+1,pos))))
                    turns.append(dict(turn=i+1,positions=pos,views=before+[view],probability=p))
            cases.append(dict(color=color,turns=turns))
    def save(path,obj):
        if path.exists(): assert json.loads(path.read_bytes())==obj,path
        else: path.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")
    assert any(t["probability"]>=model["threshold"] for c in cases for t in c["turns"])
    save(HERE/"parity.json",cases)
    p=json.loads((ROOT/"benchmarks/plans"/(FIRST+".json")).read_text())
    old=set(tuple(m) for m in (p["openings"]+p["safetyOpenings"]))
    rng=random.Random(319910663)
    lines=[]
    while len(lines)<13:
        board=chess.Board(); moves=[]
        for _ in range(4):
            options=sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                 and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                 and (board.piece_type_at(m.from_square)!=chess.PAWN or chess.square_file(m.from_square) in range(1,7)))
            move=rng.choice(options);moves.append(move);board.push_uci(move)
        if tuple(moves) not in old and moves not in lines:lines.append(moves)
    for file in ("register.py","models.json","parity.json","probe.cpp","build.py","pressure.hpp","field.py"):
        path=HERE/file;p["hashes"][str(path.relative_to(ROOT))]=digest(path)
    p.update(id=STUDY,output="results/"+STUDY,openings=lines[1:],safetyOpenings=lines[:1],
             firstSeed=3199100001,safetySeed=3199090001,probeSeed=3199094127,bootstrapSeed=3199107123,
             question="Does privately forecasting the opponent's large exact pool identify when a hidden move earns field points?",
             candidate=p["candidate"]+" Enable the identical choice rule only at the fixed rich model's original training 90th percentile. New v7 native and Python probability parity required to 1e-11 on both seats of an archived training game. First move of White abstains. No model adaptation, hidden referee input or enemy clock. All field openings and seed ranges are fresh.",
             predictor=digest(HERE/"models.json"),previousField=FIRST)
    save(ROOT/"benchmarks/plans"/(STUDY+".json"),p)
    print(STUDY,len(cases[0]["turns"])+len(cases[1]["turns"]))
if __name__=="__main__":register()
