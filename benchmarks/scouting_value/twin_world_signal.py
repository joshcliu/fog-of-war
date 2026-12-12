"""Estimate repeatable hidden-world effects from separately seeded matched continuations."""
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.grade_paired_ray import read_returns
from benchmarks.submission_composition.study import read,save,sha

DESIGN=Path(__file__).with_name("twin_world_signal.json")


def estimate(cell):
    # dimensions: defender, hidden variant, continuation seed, first action
    delta=(cell[:,:,:,1]-cell[:,:,:,0]).mean(axis=0)
    common=delta.mean(axis=0)
    interaction=(delta[1]-delta[0])/2
    specific=pooled=0.
    for first,second in ((0,1),(1,0)):
        # Ties select each move with equal probability.
        specific+=np.mean(np.sign(delta[:,first])*delta[:,second])/4
        pooled+=np.sign(common[first])*common[second]/4
    return [common.prod(),interaction.prod(),specific,pooled,specific-pooled]


def main():
    d=read(DESIGN); p=read(ROOT/d["source"]); plan=read(ROOT/p["twins"])
    lookup={}
    for j in plan["jobs"]:
        c=plan["cases"][str(j["parent"])]
        key=(c["family"],j["opponent"],j["repeat"])
        assert lookup.setdefault(key,j["seed"])==j["seed"]
    assert all(lookup[f,o,0]!=lookup[f,o,1] for f in range(32) for o in plan["opponents"])
    table,_,pins=read_returns(p,plan)
    complete=[i for i,r in enumerate(table) if np.isfinite(r).all()]
    failed=[i for i in range(32) if i not in complete]
    assert len(complete)==31 and len(failed)==1
    x=np.array([estimate(table[i]) for i in complete])
    # Invariance to swapping physical variants and exchanging action identities.
    for i,row in zip(complete,x):
        assert np.allclose(row,estimate(table[i,:,::-1])) and np.allclose(row,estimate(table[i,:,:,:,::-1]))
    draws=x[np.random.default_rng(d["seed"]).integers(len(x),size=(10000,len(x)))].mean(axis=1)
    ci=np.quantile(draws,[.025,.975],axis=0).T
    result=dict(families=len(x),excluded=failed,metrics=dict(zip(
        ["commonSquared","interactionSquared","variantAwareGainVsTie","pooledGainVsTie","variantAwareMinusPooled"],
        [dict(mean=m,interval=v.tolist()) for m,v in zip(x.mean(axis=0),ci)])),
        passed=bool(ci[1,0]>0 and ci[4,0]>0),source=sha(ROOT/p["twins"]),
        code=sha(Path(__file__).resolve()),pinnedOutcomes=len(pins))
    folder=ROOT/"results"/d["id"];save(folder/"protocol.json",d);save(folder/"review.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("Audit hidden-world advantages across independent seeds"):
        main()
