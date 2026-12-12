"""Seal the privately selected Linux cost qualification independently from game outcomes."""
from datetime import datetime,timezone
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.build import FORECAST,RATES
from benchmarks.king_support.proposal import quotas,systematic
from benchmarks.king_support.study import forecast
from benchmarks.submission_composition.study import read,sha


def fixtures():
    from collections import Counter
    import math
    import random
    r=random.Random(461117702)
    for m in (1,2,12,31,32,33,58):
        counts={i:(1 if i%3==0 else 80) for i in range(m)}
        slots=min(32,sum(counts.values()))
        probs=[r.random()**4+1e-5 for _ in counts]
        probs=[v/sum(probs) for v in probs]
        expected=forecast(counts,probs,True)["include"]
        q=quotas(list(counts.values()),probs,slots)
        edges=[sum(q[:i]) for i in range(len(q)+1)]
        breaks=sorted({0.,1.,*(float(e%1.) for e in edges)})
        hits=Counter()
        for lo,hi in zip(breaks,breaks[1:]):
            if hi-lo<1e-12:continue
            draws=systematic(q,slots,(hi+lo)/2)
            assert sum(draws)==slots and all(0<=a<=b for a,b in zip(draws,counts.values()))
            for i,n in enumerate(draws):
                if n:hits[i]+=hi-lo
        assert all(math.isclose(hits[s],expected[s],abs_tol=1e-10) for s in counts)


def register():
    designfile=Path(__file__).with_name("cost_design.json").relative_to(ROOT)
    design=read(ROOT/designfile)
    parentfile=Path("benchmarks/plans")/(design["parentJob"]+".json")
    old=read(ROOT/parentfile)
    evidence=ROOT/"results/local-king-support-proposal-2026-11-17-v1"
    assert read(evidence/"review.json")["passed"]
    fixtures()
    records=read(evidence/"local-sampler-fixtures.json")
    assert any(r["eligible"] and max(r["locations"])>1 for r in records)
    sources=[designfile,parentfile,Path(RATES),*(p.relative_to(ROOT) for p in Path(__file__).parent.glob("*.py")),
             Path("benchmarks/king_support/design.json"),Path("benchmarks/checkpoint_routing/paired_reply.py"),
             Path("benchmarks/private_danger/histogram.py")]
    hashes=dict(old["hashes"])
    hashes.update({str(n):sha(ROOT/n) for n in sources})
    origin=old["output"]
    remote=dict(old["remoteHashes"])
    plan=dict(id=design["id"],registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+design["id"],
              origin=origin,parentPackage=origin+"/release/package",parentProtocol=str(parentfile),design=design,
              nativePython=old["python"],runner="benchmarks/king_support/cost.py",hashes=hashes,remoteHashes=remote,
              developmentReceipt=sha(evidence/"review.json"),fixtures=sha(evidence/"local-sampler-fixtures.json"))
    with (ROOT/"benchmarks/plans"/(plan["id"]+".json")).open("x") as f:
        json.dump(plan,f,indent=2)
        f.write("\n")
    print(plan["id"],plan["developmentReceipt"])


if __name__=="__main__":
    with compute_slot("freeze broader king proposal engineering qualification"):
        register()
