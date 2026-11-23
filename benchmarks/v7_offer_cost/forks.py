"""Seal private action choices, then compare their already paired whole-game returns."""
from pathlib import Path
import json
import random
import subprocess
import tempfile
from statistics import mean
from collections import Counter,defaultdict
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.concealment_forks import STUDY,grade
from benchmarks.v7_hidden_reply.build import ROOT
HERE=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_bytes())
def run(out=None):
    if out is None:out=ROOT/"results/local-v7-offer-cost-forks-2026-11-23-v1"
    out.mkdir(exist_ok=False)
    cases=[];lines=[]
    for path in sorted((STUDY/"pilot").glob("*/decision.json")):
        row=load(path);r=row["row"];mass=Counter()
        for fen,w in row["weightedSearchRoots"]:
            assert w>=0
            if w:mass[fen]+=w
        total=mass.total();assert total>0
        moves=r["move"],r["pairAlternative"]
        cases.append((path.parent,row["ply"],moves,r["pairNativeUtility"]-r["pairOtherUtility"],[w/total for w in mass.values()]))
        for fen in mass:lines.extend((fen,*moves))
    assert len(cases)==186
    src=ROOT/"results/sketch5-v7-obscuro-response-field-2026-11-23-v1/sources"
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);f=d/"main.cpp";exe=d/"offer"
        f.write_text((src/"brain.cpp").read_text().split("int main(",1)[0]+(HERE/"score.inc").read_text())
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,"-I",HERE,f,"-o",exe],check=True)
        data=iter(subprocess.run([exe],input="\n".join(lines)+"\n",capture_output=True,text=True,check=True).stdout.splitlines())
    sealed={}
    for folder,ply,actions,cost,weights in cases:
        x=[[0.]*5 for _ in range(2)]
        for w in weights:
            for arm in x:
                p,lose,win,drop=map(float,next(data).split())
                for j,n in enumerate((p,lose,win,drop>=3,drop if drop>=3 else 0)):arm[j]+=w*n
        a,b=x
        gain=b[0]-a[0]
        raw=(ply//2+1>=5 and cost<=.10 and gain>=.04 and .5*gain>max(0.,cost) and b[1]<=a[1]+1e-12 and b[2]+1e-12>=a[2])
        protected=raw and b[3]<=a[3]+1e-12 and b[4]<=a[4]+1e-12
        sealed[folder.name]=dict(ply=ply,moves=actions,uncosted=raw,protected=protected,native=a,alternate=b)
    assert next(data,None) is None
    choices=out/"proposals.json";choices.write_text(json.dumps(sealed,sort_keys=True)+"\n")
    primary={r["id"] for r in load(STUDY/"sealed-choices.json")}
    groups=defaultdict(list)
    for gid,r in load(choices).items():
        d=STUDY/"pilot"/gid
        groups["evaluation" if gid in primary else "earlier"].append(grade(d,r,load(d/"enrollment.json")["opening"]))
    report={}
    for name,rows in groups.items():
        by=defaultdict(list);comp=defaultdict(list)
        switches=[r for r in rows if r["protected"]]
        for r in rows:
            a,b=r["points"]
            by[r["opening"]].append((b-a)/4 if r["protected"] else 0.)
            comp[r["opening"]].append((int(r["protected"])-int(r["uncosted"]))*(b-a)/4)
        v=[mean(z) for z in by.values()];rng=random.Random(3200478901)
        draws=sorted(mean(rng.choices(v,k=len(v))) for _ in range(10000))
        effect=mean(v);relative=mean(map(mean,comp.values()));families=len({s["opening"] for s in switches})
        report[name]=dict(positions=len(rows),rawSwitches=sum(r["uncosted"] for r in rows),switches=len(switches),
            families=families,originalPoints=sum(r["points"][0] for r in switches),changedPoints=sum(r["points"][1] for r in switches),
            meanGain=effect,paired95=[draws[249],draws[9749]],relativeToUncosted=relative,
            passes=families>=6 and effect>=.03 and draws[249]>0 and relative>0)
    (out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)
if __name__=="__main__":
    with compute_slot("obscuro-response-cost-forks"):run()
