"""Upper bound a one-decision oracle using separate paired terminal futures."""
from collections import Counter
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_paired_preference.study import read


def pair_stat(pair1, pair2):
    a,b = pair1
    c,d = pair2
    return (a+b+c+d)/4 + .125 + .5*(b-a)*(d-c)


def bound(cases):
    counts=Counter(c["opening"] for c in cases)
    native=alternate=square=hindsight=forward=forward_native=weighted_t=sum_sq=0.
    for c in cases:
        pairs=c["samples"]
        assert len(pairs)==4
        w=1/(len(counts)*counts[c["opening"]])
        a,b=map(statistics.mean,zip(*pairs))
        native+=w*a
        alternate+=w*b
        hindsight+=w*max(a,b)
        ds=[b-a for a,b in pairs]
        square+=w*statistics.mean(x*y for x,y in itertools.combinations(ds,2))
        chosen=int(sum(ds[:2])>0)
        forward+=w*statistics.mean(sample[chosen] for sample in pairs[2:])
        forward_native+=w*statistics.mean(sample[0] for sample in pairs[2:])
        for i in (0,2):
            t=pair_stat(pairs[i],pairs[i+1])
            assert .125<=t<=1.125
            weighted_t+=w/2*t
            sum_sq+=(w/2)**2
    penalty=math.sqrt(math.log(20)*sum_sq/2)
    return dict(openings=len(counts),origins=len(cases),terminalBranches=8*len(cases),
                failedBranches=sum(c["failed"] for c in cases),native=native,alternate=alternate,
                hindsightChoice=hindsight,firstTwoSelectLastTwoGain=forward-forward_native,
                meanSquaredLatentGainEstimate=square,meanT=weighted_t,
                independentFuturesUpper95=min(1.,weighted_t+penalty),oneSidedAllowance=penalty)


def contracts():
    corners=list(itertools.product((0.,1.),repeat=2))
    values=[pair_stat(x,y) for x,y in itertools.product(corners,repeat=2)]
    assert (min(values),max(values))==(.125,1.125)
    for raw in itertools.product(range(3),repeat=4):
        if not sum(raw):continue
        weights=[x/sum(raw) for x in raw]
        value=sum(p*q*pair_stat(x,y) for x,p in zip(corners,weights) for y,q in zip(corners,weights))
        means=[sum(p*x[k] for x,p in zip(corners,weights)) for k in (0,1)]
        assert value>=max(means)-1e-12
        assert abs(value-((sum(means)/2)+.125+.5*(means[1]-means[0])**2))<1e-12
    return len(values)


def review(study, dest):
    if not (study/"summary.json").is_file():
        raise ValueError("wait for the original prospective grading to close")
    plan=read(study/"protocol.json")
    official=read(study/"summary.json")
    if official.get("status")=="integrity failure":
        raise ValueError("study stopped on an integrity failure")
    source=hashlib.sha256()
    cases=[]
    missing=Counter()
    for spec in plan["slots"]:
        loc=study/spec["stage"]/spec["id"]
        r=read(loc/"result.json")
        assert r["ok"] and r["spec"]==spec
        if spec["stage"]!="pilot":continue
        if not r["enrolled"]:
            missing[spec["opponent"]]+=1
            continue
        samples=[]
        failed=0
        decision=read(loc/"decision.json")
        labels=r["pairs"] if "pairs" in r else read(loc/"outcomes.json")
        assert len(labels)==len(spec["futureSeeds"])==4
        for i,seed in enumerate(spec["futureSeeds"]):
            pair=read(loc/f"pair-{i}.json")
            assert pair["seed"]==seed and pair["arms"]["a"]["probes"]==pair["arms"]["b"]["probes"]
            assert pair["arms"]["a"]["startClocks"]==pair["arms"]["b"]["startClocks"]==decision["clocks"]
            both=[]
            for tag,key in (("a","move"),("b","pairAlternative")):
                file=loc/f"r{i}-{tag}.json.gz"
                raw=file.read_bytes()
                source.update(str(file.relative_to(study)).encode()+b"\0"+hashlib.sha256(raw).digest())
                game=json.loads(gzip.decompress(raw))
                chosen=decision["row"][key]
                assert game["outcome"]==labels[i][tag]==pair["arms"][tag]["outcome"]
                assert pair["actions"][tag]==chosen==game["trace"][decision["ply"]]["move"]
                assert game["outcome"]["result"] in ("1-0","0-1","1/2-1/2")
                both.append(points(game["outcome"],spec["side"]))
                failed+=int(bool(game["outcome"].get("failedSide")))
            samples.append(both)
        cases.append(dict(id=spec["id"],opponent=spec["opponent"],opening=r["opening"],samples=samples,failed=failed))
    panels={op:bound([c for c in cases if c["opponent"]==op]) for op in sorted({c["opponent"] for c in cases})}
    output=dict(protocol=hashlib.sha256((study/"protocol.json").read_bytes()).hexdigest(),
                method=hashlib.sha256(Path(__file__).with_name("opportunity.md").read_bytes()).hexdigest(),
                code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),source=source.hexdigest(),
                primaryOpponent="candidate (submitted V6)",cases=cases,panels=panels,missing=dict(missing),
                cornerChecks=contracts(),strengthMatches=0)
    with dest.open("x") as f:
        json.dump(output,f,indent=2)
        f.write("\n")
    print(json.dumps(dict(panels=panels,missing=dict(missing))))


if __name__=="__main__":
    with compute_slot("Opportunity for a one-decision private move selector"):
        review(Path(sys.argv[1]),Path(sys.argv[2]))
