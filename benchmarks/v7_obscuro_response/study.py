"""Train a small target-specific failure predictor and grade disjoint archived games."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_hidden_reply.build import ROOT, HERE as THREAT, MOBILITY, PREDICTOR

HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"predictor-protocol.json").read_bytes())
DEV=PLAN["train"][0]
def collect(exe,study,test,development):
    cases=[];roster=[];duplicates=0
    for path in sorted((ROOT/"results"/study/"match").glob("*/replay.json.gz")):
        g=json.load(gzip.open(path));s=json.loads((path.parent/"spec.json").read_bytes())
        receipt="score.json" if study==DEV else "audited.json"
        if not (path.parent/receipt).exists():continue
        names=[g[seat] for seat in ("white","black")]
        if test:
            sides=[None,None];rival=s.get("opponent")
            if rival not in ("v7","v6"):continue
            idx=int(s["color"]=="white")
            assert names[idx]=="Fogitos "+rival,(names,s)
            sides[idx]=rival
        else:
            native={"tactical":"v7","submitted-v6":"v6","ordinary":"v7","v7":"v7","v6":"v6"}
            sides=[native.get(k) for k in names]
        if not any(sides):continue
        transcript=" ".join(f["move"] for f in g["frames"][1:])
        hashed=hashlib.sha256(transcript.encode()).hexdigest()
        for i,side in enumerate(sides):
            if not side:continue
            key=(side,hashed)
            if test and key in development:
                sides[i]=None;duplicates+=1
            elif not test:development.add(key)
        if not any(sides):continue
        roster.append(transcript)
        cases.append((s,sides,len(g["frames"])-1))
    text=subprocess.run([exe],input="".join(line+"\n" for line in roster),text=True,capture_output=True,check=True).stdout
    parts=text.split("end\n");assert parts.pop()=="" and len(parts)==len(cases)
    output=[]
    for (s,sides,last),part in zip(cases,parts):
        for line in part.splitlines():
            ply,y,*xs=line.split();ply=int(ply);family=sides[ply%2]
            if family is None or ply<len(s.get("opening",[])):continue
            assert int(y)==0 or ply+1==last
            output.append(dict(study=study,seed=s["seed"],game=s["id"],family=family,ply=ply,y=int(y),x=list(map(float,xs))))
    return output,dict(games=len(cases),excludedDuplicateSeats=duplicates)

def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-40.,40.)))
def fit(x,y):
    mu=x.mean(axis=0);sd=np.maximum(.001,x.std(axis=0))
    z=np.c_[np.ones(len(x)),(x-mu)/sd]
    penalty=np.array([0]+[5]*(z.shape[1]-1))
    b=np.zeros(z.shape[1])
    for _ in range(50):
        p=sigmoid(z@b)
        grad=z.T@(p-y)+penalty*b
        change=np.linalg.solve((z.T*(p*(1-p)))@z+np.diag(penalty),grad)
        b-=change
        if np.max(np.abs(change))<1e-8:break
    assert np.max(np.abs(z.T@(sigmoid(z@b)-y)+penalty*b))<1e-5
    return dict(mu=mu.tolist(),sd=sd.tolist(),b=b.tolist())
def predict(x,m):
    return sigmoid(m["b"][0]+((x-m["mu"])/m["sd"])@m["b"][1:])
def auc(y,p):
    # Mann–Whitney comparison with half credit for equal scores.
    negatives=np.sort(p[y==0]);pos=p[y==1]
    return float(np.mean((np.searchsorted(negatives,pos,"left")+np.searchsorted(negatives,pos,"right"))/(2*len(negatives))))
def grade(rows,models):
    x=np.asarray([r["x"] for r in rows]); y=np.asarray([r["y"] for r in rows])
    metrics={};losses={}
    for name,m in models.items():
        p=predict(x[:,:len(m["mu"])],m)
        losses[name]=-(y*np.log(p)+(1-y)*np.log1p(-p))
        metrics[name]=dict(logLoss=float(np.mean(losses[name])),expected=float(np.sum(p)),auc=auc(y,p))
    d=losses["baseline"]-losses["obscuro"];blocks={}
    for r,v in zip(rows,d):
        key=(r["study"],r["seed"])
        a=blocks.setdefault(key,[0.,0]);a[0]+=v;a[1]+=1
    block=np.array(list(blocks.values()));rng=np.random.default_rng(3200374351)
    samples=block[rng.integers(len(block),size=(10000,len(block)))].sum(axis=1)
    return dict(decisions=len(rows),losses=int(sum(y)),models=metrics,delta=float(np.mean(d)),
        paired95=np.quantile(samples[:,0]/samples[:,1],[.025,.975]).tolist(),blocks=len(block))
def run():
    out=ROOT/"results/local-v7-obscuro-response-2026-11-23-v1"
    out.mkdir(exist_ok=True)
    if any(out.iterdir()):raise FileExistsError(out)
    dev=set();meta={};panels={}
    with tempfile.TemporaryDirectory() as d:
        t=Path(d);src=MOBILITY/"sources"
        code=(src/"brain.cpp").read_text().split("int main(",1)[0]
        code+='\nnamespace obscuro {\n#include "private_reply.hpp"\n#include "reply.hpp"\n}\n'
        (t/"probe.cpp").write_text(code+(HERE/"probe.inc").read_text())
        exe=t/"probe"
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,"-I",PREDICTOR.parent,"-I",THREAT,
                        "-I",HERE,t/"probe.cpp","-o",exe],check=True)
        for s in PLAN["train"]+PLAN["test"]:
            panels[s],meta[s]=collect(exe,s,s in PLAN["test"],dev)
    train=sum((panels[s] for s in PLAN["train"]),[])
    x=np.array([r["x"] for r in train]);y=np.array([r["y"] for r in train])
    models={"baseline":fit(x[:,:1],y),"obscuro":fit(x,y)}
    (out/"models.json").write_text(json.dumps(models,sort_keys=True,indent=2)+"\n")
    tested=sum((panels[s] for s in PLAN["test"]),[])
    groups={s:grade(panels[s],models) for s in PLAN["test"]}
    groups.update({name:grade([r for r in tested if r["family"]==name],models) for name in ("v7","v6")})
    groups["pooled"]=grade(tested,models)
    passed=all(g["delta"]>0 for g in groups.values()) and groups["pooled"]["paired95"][0]>0 and groups["pooled"]["losses"]>=40
    with gzip.open(out/"observations.jsonl.gz","wt") as f:
        for rows in panels.values():
            for row in rows:print(json.dumps(row),file=f)
    result=dict(passes=passed,trainingDecisions=len(train),trainingPositives=int(sum(y)),groups=groups,rosters=meta)
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
if __name__=="__main__":
    with compute_slot("obscuro-private-response-prediction"):
        run()
