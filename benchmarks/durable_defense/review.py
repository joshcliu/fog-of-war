"""Compare frozen private choices on paired terminal continuations; resample original positions."""
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read, save


def analyze(folder, choices):
    plan=read(folder/"protocol.json")
    measurements={r["parent"]:r for r in map(read, sorted(choices.glob("choice-*.json")))}
    assert len(measurements)==len(plan["cases"])
    if not (folder/"independent-review.json").exists():
        review(folder)
    rows=read(folder/"rows.json")
    assert all(r["status"]=="complete" for r in rows)
    outcomes={}
    for r in rows:
        j=r["job"]
        p=j["parent"]
        side=plan["cases"][str(p)]["side"]
        outcomes[p,j["opponent"],j["repeat"],j["action"]]=(.5 if r["result"]=="1/2-1/2" else
                                                             float((r["result"]=="1-0")== (side=="white")))
    tables={}
    for opp in ("release","misty-resolve"):
        families=[]
        for p,m in measurements.items():
            arms=[0,1,m["ordinary"]["action"],m["tactical"]["action"]]
            families.append([sum(outcomes[p,opp,r,a] for r in range(2)) for a in arms])
        rng=random.Random(121205097)
        contrasts=[]
        for i in range(3):
            differences=[(f[3]-f[i])/2 for f in families]
            samples=sorted(sum(rng.choices(differences,k=len(differences)))/len(differences) for _ in range(5000))
            contrasts.append(dict(gain=sum(differences)/len(differences),interval=[samples[124],samples[4874]]))
        tables[opp]=dict(gamesPerPolicy=2*len(families),names=["original","minimumRisk","ordinary","tactical"],
                         points=list(map(sum,zip(*families))),tacticalContrasts=contrasts,byFamily=families)
    passed=(all(c["interval"][0]>0 for table in tables.values() for c in table["tacticalContrasts"])
            and all(m["ordinary"]["status"]=="measured" for m in measurements.values()))
    result=dict(positions=len(measurements),branches=len(rows),opponents=tables,advance=passed)
    save(folder/"policy-comparison.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("durable reply terminal and receipt audit"):
        analyze(Path(sys.argv[1]),Path(sys.argv[2]))
