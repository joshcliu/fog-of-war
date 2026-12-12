"""Read back the frozen checkpoint and explain the neural policy's held-out king losses."""
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.private_attack_map_study import prepared
from benchmarks.public_prior.inference import Prior
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.submission_composition.study import read,save,sha
from research.private_attack_map import AttackMap,project
from referee import fow_moves,outcome,position_key

def main(out):
    p=read(out/"protocol.json")
    parent=read(ROOT/p["parent"])
    assert sha(out/"checkpoint.json")==read(out/"review.json")["checkpoint"]
    model=AttackMap.load(out/"checkpoint.json")
    weights={k:v.astype(np.float64) for k,v in Prior(ROOT/parent["prior"]).weights.items()}
    cases=read(out/"cases.json")
    evidence=[]
    for spec,case in zip(read(out/"split.json")["test"],cases,strict=True):
        assert spec["game"]==case["game"]
        if not case["selectedKingLoss"]["prior"]:
            continue
        b,reps,f,_=prepared(spec,p["seed"])
        priors=dict(zip(f["legal"],map(float,reference(f,weights)),strict=True))
        records={}
        for m in f["legal"]:
            post=project(f,m)
            risk=model.probabilities(post,post[0].index("K"))[0][1]
            b.push_uci(m);k=position_key(b);reps[k]+=1
            end=outcome(b,reps)
            safe=end is None or end[0]!=("0-1" if f["side"]=="white" else "1-0")
            reps[k]-=1;b.pop()
            records[m]=dict(prior=priors[m],risk=risk,score=priors[m]*(1.-risk),safe=safe)
        native=max(records,key=lambda m:records[m]["prior"])
        selected=max(records,key=lambda m:records[m]["score"])
        assert native==case["choices"]["prior"] and selected==case["choices"]["memory"]
        assert not records[native]["safe"]
        alternatives=[m for m,r in records.items() if r["safe"]]
        best=max(alternatives,key=lambda m:priors[m]) if alternatives else None
        evidence.append(dict(game=spec["game"],side=spec["side"],ply=spec["ply"],original=native,
                         originalEvidence=records[native],safeActions=len(alternatives),menu=len(records),
                         bestSafeByPrior=best,safeAlternativeEvidence=records[best] if best else None))
    save(out/"loss-review.json",dict(source=sha(out/"cases.json"),decisions=evidence))
    print(json.dumps(dict(losses=len(evidence),avoidable=sum(r["safeActions"]>0 for r in evidence),
        predictedRisk=[round(r["originalEvidence"]["risk"],3) for r in evidence])))

if __name__=="__main__":
    with compute_slot("audit private attack probabilities on actual losses"):
        main(Path(sys.argv[1]))
