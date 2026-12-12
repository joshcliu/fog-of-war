"""Paired CPU timing and exact-decision regression for grouped private inference."""
from pathlib import Path
import sys
from statistics import median
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.batched_private_replies import BatchedReuse, Reuse, torch
from benchmarks.strategic_options.first_reply_study import WEIGHTS
from benchmarks.submission_composition.study import read,save,sha


def run():
    torch.set_num_threads(1)
    fixtures=ROOT/"results/local-wide-policy-qualification-2026-11-17-v1/fixtures.json"
    lib=ROOT/"results/local-wide-private-policy-reuse-2026-11-17-v1/wide-policy.so"
    cases=read(fixtures)
    folder=ROOT/"results/local-batched-private-replies-2026-11-17-v1"
    folder.mkdir(exist_ok=True)
    save(folder/"protocol.json",dict(exposedTimingFixtures=len(cases),cpuThreads=1,batchSize=8,
        comparison="Two repetitions per arm per fixture, alternate order, 60s deadline. Compare both completed stages.",
        gate="All 32/128 decisions identical and maximum value delta below 0.00001, at least 15% median end-to-end reduction to warrant a new Linux timing trial. No strength claims.",
        hashes={str(f.relative_to(ROOT)):sha(f) for f in (fixtures,lib,WEIGHTS,Path(__file__).resolve(),Path(__file__).resolve().with_name("batched_private_replies.py"))}))
    engines = {"single":Reuse(lib,WEIGHTS),"batch":BatchedReuse(lib,WEIGHTS)}
    rows=[]
    for rep in range(2):
        for i,c in enumerate(cases):
            r=c["row"];roots=[r["roots"][j] for j in c["order"]]
            arms = ("single","batch") if (i+rep)%2==0 else ("batch","single")
            row=dict(repeat=rep,fixture=i)
            for arm in arms:
                began=monotonic()
                x=engines[arm].choose(r,c["views"],c["actions"],roots,began+60)
                assert [s["n"] for s in x["stages"]]==[32,128]
                row[arm]=x
            rows.append(row)
    nanos=[]
    choices=True
    for r in rows:
        for a,b in zip(r["single"]["stages"],r["batch"]["stages"],strict=True):
            choices &= a["choice"]==b["choice"]
            nanos.extend(abs(x-y) for x,y in zip(a["values"],b["values"],strict=True))
    ratio=median(r["batch"]["seconds"]/r["single"]["seconds"] for r in rows)
    result=dict(positions=len(cases),pairs=len(rows),identicalDecisions=choices,maxValueDifference=max(nanos),
         medianSingle=median(r["single"]["seconds"] for r in rows),medianBatch=median(r["batch"]["seconds"] for r in rows),
         pairedTimeRatio=ratio,warrantsLinux=choices and max(nanos)<1e-5 and ratio<=.85)
    save(folder/"review.json",dict(summary=result,rows=rows))
    print(result)


if __name__=="__main__":
    with compute_slot("measure paired grouped private inference"):
        run()
