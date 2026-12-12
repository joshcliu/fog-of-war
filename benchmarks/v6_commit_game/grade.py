"""Choose policies on archived trees, persist them, then read independent trees for grading."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
from checks import check
from solver import Game,solve

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot

OUT=ROOT/"results/local-v6-commit-game-2026-11-21-v1"


def read(path):
    return json.loads(path.read_bytes())


def save(path,data):
    text=json.dumps(data,indent=2,allow_nan=False)
    with path.open("x") as out:
        out.write(text+"\n")


def make(folder,arm):
    receipt=read(folder/"receipts.json")[arm]
    archive=folder/(arm+".gz")
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==receipt["archiveHash"]
    with gzip.open(archive,"rt") as src:
        game=Game(src)
    native=[receipt["native"][m] for m in game.moves]
    return game,native


def main():
    ntests=check()
    rows=[]
    for case in read(OUT/"inputs.json")["roster"]:
        key=case["panel"]+"-"+str(case["family"])
        game,native=make(OUT/key,"source")
        start=time.monotonic()
        mix,certificate=solve(game,native)
        rows.append(dict(case=key,moves=game.moves,native=native,candidate=mix.tolist(),
            nativeSecurity=game.assess(native)[0],sourceCertificate=certificate,seconds=time.monotonic()-start))
    sealed=OUT/"sealed-policies-v2.json"
    save(sealed,rows)
    graded=[]
    for row in read(sealed):
        game,reference=make(OUT/row["case"],"independent")
        assert game.moves==row["moves"]
        a,b=row["native"],row["candidate"]
        va,vb=game.assess(a)[0],game.assess(b)[0]
        fa,fb=game.assess(a,best=False)[0],game.assess(b,best=False)[0]
        graded.append(dict(case=row["case"],ordinaryWorst=va,candidateWorst=vb,worstGain=vb-va,
                           ordinaryFixed=fa,candidateFixed=fb,fixedGain=fb-fa,
                           nativeTop=game.moves[np.argmax(a)],candidateTop=game.moves[np.argmax(b)],
                           otherTreeNative=game.moves[np.argmax(reference)],
                           policyTV=float(np.abs(np.asarray(a)-b).sum()/2),offPathMass=float(game.weights[game.off].sum())))
    gains=[r["worstGain"] for r in graded]
    passed=all(r["sourceCertificate"]["certified"] for r in rows)
    mean=float(np.mean(gains))
    fixed=float(np.mean([r["fixedGain"] for r in graded]))
    improved=sum(g>1e-10 for g in gains)
    result=dict(checkedBruteForceValues=ntests,cases=len(rows),certified=passed,
                meanWorstGain=mean,improved=improved,meanFixedGain=fixed,
                gatesPassed=bool(passed and mean>=.015 and improved>=8 and fixed>=0),
                scored=graded,seal=hashlib.sha256(sealed.read_bytes()).hexdigest())
    save(OUT/"grade.json",result)
    print({k:v for k,v in result.items() if k not in ("scored","seal")})


if __name__=="__main__":
    with compute_slot("Grade announced root strategies on independently constructed private trees"):
        main()
