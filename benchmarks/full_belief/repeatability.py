"""Cross-fit action choices over independent repeats of the archived Fogitos twin games."""
from pathlib import Path
import sys
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def load(design):
    source = read(ROOT/design["priorAudit"])
    cells = np.full((32,2,2,2,2),np.nan)  # family, defender, repeat, situation, action
    origins = {}
    proofs = {}
    snapshots = {}
    for file,segment in zip(design["plans"],source["segments"]):
        p = read(ROOT/file)
        out = ROOT/p["output"]
        assert read(out/"protocol.json") == p and sha(out/"progress.jsonl") == segment["progress"]
        closed = [json.loads(s)["index"] for s in (out/"progress.jsonl").read_text().splitlines() if json.loads(s)["ok"]]
        assert len(closed) == segment["completed"]
        for idx in closed:
            job=p["jobs"][idx]
            case=p["cases"][str(job["parent"])]
            path=out/f"branch-{idx:04d}"/"result.json"
            result=read(path)
            assert result["job"]==job and result["status"]=="complete" and min(result["clocks"])>0
            origin=(case["originSeed"],case["opening"],tuple(case["actions"]))
            family,variant,side=case["family"],case["variant"],case["side"]
            assert origins.setdefault(family,origin)==origin
            if variant == 0:
                assert case["native"]==case["actions"][0]
            defender=p["opponents"].index(job["opponent"])
            rep=job["repeat"]
            group=(family,defender,rep)
            assert snapshots.setdefault(group,result["receipt"][side])==result["receipt"][side]
            assert proofs.setdefault((*group,variant),(job["seed"],result["receipt"]))==(job["seed"],result["receipt"])
            key=(*group,variant,job["action"])
            assert np.isnan(cells[key])
            cells[key]={"1/2-1/2":.5,"1-0":float(side=="white"),"0-1":float(side=="black")}[result["result"]]
        assert sha(out/"pins.json")==segment["pins"]
    assert np.isnan(cells).sum()==1 and len(origins)==32 and len(set(x[0] for x in origins.values()))==32
    assert len(set(x[1] for x in origins.values()))==32
    for (family,op,rep,variant),(seed,_) in proofs.items():
        assert seed != proofs[family,op,1-rep,variant][0]
    return cells


def summarize(cells,seed):
    totals = {m:[] for m in ("same","transferred","averaged","otherOpponent")}
    for game in cells:
        benefits = {m:[] for m in totals}
        for op,repeat,world in np.ndindex(2,2,2):
            available = game[op,1-repeat]
            forecasts = dict(same=available[world],transferred=available[1-world],averaged=available.mean(0),
                             otherOpponent=game[1-op,1-repeat].mean(0))
            for key,q in forecasts.items():
                alternative = int(q[1]>q[0])
                actual = game[op,repeat,world]
                benefits[key].append(actual[alternative]-actual[0])
        for key in totals:
            totals[key].append(np.mean(benefits[key]))
    totals["averagedMinusTransferred"] = np.subtract(totals["averaged"],totals["transferred"])
    totals["sameMinusTransferred"] = np.subtract(totals["same"],totals["transferred"])
    totals["averagedMinusSame"] = np.subtract(totals["averaged"],totals["same"])
    draws=np.random.default_rng(seed).integers(len(cells),size=(20000,len(cells)))
    def stats(values):
        x=np.asarray(values)
        return dict(mean=float(x.mean()),ci95=np.quantile(x[draws].mean(1),[.025,.975]).tolist())
    return {k:stats(v) for k,v in totals.items()}


def run():
    path=Path(__file__).with_name("repeatability_design.json")
    design=read(path)
    cells=load(design)
    complete=~np.isnan(cells).any(axis=(1,2,3,4))
    assert complete.sum()==31
    report=summarize(cells[complete],design["bootstrapSeed"])
    sensitivity={str(s):summarize(np.nan_to_num(cells,nan=s),design["bootstrapSeed"]) for s in (0,.5,1)}
    passed=all(report[k]["ci95"][0]>0 and all(t[k]["mean"]>0 for t in sensitivity.values())
               for k in ("averaged","averagedMinusTransferred"))
    save(ROOT/design["output"],dict(design=sha(path),code=sha(Path(__file__)),review=sha(ROOT/design["priorAudit"]),
                                    families=31,missingCell=np.argwhere(np.isnan(cells)).tolist(),
                                    sourceBranches=511,passed=bool(passed),primary=report,sensitivity=sensitivity))
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("compare held-repeat returns across indistinguishable private situations"):run()
