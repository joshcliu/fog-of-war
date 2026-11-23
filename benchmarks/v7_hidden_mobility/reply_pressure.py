"""Blindly rank two proposed moves, then grade the frozen rankings using archived points."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from math import log2, isfinite
from pathlib import Path
from random import Random
from statistics import mean
import subprocess
import tempfile
from benchmarks.greek_gift_model.concealment_forks import STUDY,grade
from benchmarks.compute_slot import compute_slot

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def run():
    out=ROOT/"results/local-v7-relative-hidden-branching-2026-11-22-v1"
    out.mkdir(exist_ok=False)
    cases=sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(cases)==186
    inputs=[]; cases_with_weights=[]
    for path in cases:
        packet=read(path)
        row=packet["row"]
        actions=[row["move"],row["pairAlternative"]]
        weights=Counter()
        for fen,mass in packet["weightedSearchRoots"]:
            assert mass>=0 and isfinite(mass)
            if mass:weights[fen]+=mass
        assert weights.total()>0
        for fen in weights:inputs.extend((fen,*actions))
        cases_with_weights.append((path,packet["ply"],actions,row["pairNativeUtility"]-row["pairOtherUtility"],weights))
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/"reply-branching"
        subprocess.run(["c++","-O3","-std=c++17","-I",ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources",
                        HERE/"reply_pressure.cpp","-o",exe],check=True)
        rows=iter(subprocess.run([exe],input="\n".join(inputs)+"\n",capture_output=True,text=True,check=True).stdout.splitlines())
    sealed={}
    for path,ply,actions,cost,weights in cases_with_weights:
        views=[Counter(),Counter()]
        allowed=True
        bits=[0.,0.]
        burden=[0.,0.]
        for mass in weights.values():
            p=mass/weights.total()
            for a in range(2):
                okay,view,other,own=next(rows).split()
                allowed &= okay=="1"
                views[a][view]+=p
                bits[a]+=p*float(other)
                burden[a]+=p*float(own)
        value=[bits[a]-sum(t*log2(t) for t in views[a].values())-burden[a] for a in range(2)]
        extra=value[1]-value[0]
        sealed[path.parent.name]=dict(ply=ply,moves=actions,cost=cost,otherBits=bits,replyBurden=burden,extra=extra,
                                      eligible=allowed and cost<=.04,
                                      switch=allowed and cost<=.04 and extra>=1 and .02*extra>max(0,cost))
    assert next(rows,None) is None
    file=out/"proposals.json";file.write_text(json.dumps(sealed,sort_keys=True)+"\n")
    primary={r["id"] for r in read(STUDY/"sealed-choices.json")}
    groups=defaultdict(list)
    for gid,row in read(file).items():
        path=STUDY/"pilot"/gid
        groups["archivedEvaluation" if gid in primary else "earlier"].append(grade(path,row,read(path/"enrollment.json")["opening"]))
    summary={}
    for label,data in groups.items():
        by=defaultdict(list)
        for r in data: by[r["opening"]].append((r["points"][int(r["switch"])]-r["points"][0])/4)
        values=list(map(mean,by.values()))
        rng=Random(3198010143)
        sims=sorted(mean(rng.choices(values,k=len(values))) for _ in range(5000))
        switches=[r for r in data if r["switch"]]
        families=len({r["opening"] for r in switches})
        summary[label]=dict(decisions=len(data),eligible=sum(r["eligible"] for r in data),switches=len(switches),
                            switchedFamilies=families,nativeOnSwitches=sum(r["points"][0] for r in switches),
                            alternateOnSwitches=sum(r["points"][1] for r in switches),gain=mean(values),paired95=[sims[124],sims[4874]],
                            passes=families>=6 and mean(values)>=.03 and sims[124]>0)
    (out/"result.json").write_text(json.dumps(dict(summary=summary,rows=groups,proposals=sha256(file.read_bytes()).hexdigest()),indent=2)+"\n")
    print(summary)
if __name__=="__main__":
    with compute_slot("Relative hidden branching on private decision packets"):run()
