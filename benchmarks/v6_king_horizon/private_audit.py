"""Seal root-sample forecasts from private turns before joining the match labels."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_king_horizon.fit import OUT,CLASSES,HERE,save,sha

MATCH=ROOT/"results/sketch5-v6-king-horizon-2026-11-21-v1"

def cases():
    specs=json.loads((MATCH/"match-fixtures.json").read_bytes())
    assert len(specs)==100 and (MATCH/"match-summary.json").is_file()
    for spec in specs:
        if spec["arm"]!="control":continue
        path=MATCH/"match"/spec["id"]/"replay.json.gz"
        yield spec,path,json.loads(gzip.decompress(path.read_bytes()))

def seal():
    model=json.loads((OUT/"model.json").read_bytes())
    binary=OUT/"private-probe"
    subprocess.run(["c++","-std=c++17","-O3","-I",OUT/"sources",HERE/"private_probe.cpp","-o",binary],check=True)
    records=[]
    for spec,path,game in cases():
        frames=game["frames"]
        for seat,side in enumerate(("white","black")):
            packet=[]
            decisions=[]
            for ply,f in enumerate(frames[:-1]):
                if ply//2>=20:break
                packet.append("VIEW "+f[side])
                if ply%2!=seat:continue
                action=frames[ply+1]["move"]
                if (ply//2+1)%4==0:
                    packet.append("FORECAST "+action)
                    decisions.append(ply+1)
                packet.append("OWN "+action)
            stream="\n".join(packet)+"\n"
            raw=subprocess.check_output([binary,side,str(spec[side+"Seed"]),*map(str,model["models"][0])],
                                        input=stream,text=True,timeout=180).splitlines()
            stopped=raw.pop() if raw and raw[-1].startswith("STOP") else None
            assert len(raw)%4==0 and len(raw)//4<=len(decisions)
            assert stopped or len(raw)//4==len(decisions)
            rows=[]
            for j in range(0,len(raw),4):
                predictions={}
                for expected,line in zip((1,8,32,128),raw[j:j+4],strict=True):
                    width,n,boards,overflow,*probs=line.split()
                    assert int(width)==expected and int(n)==min(int(boards),expected)
                    v=np.array(probs,dtype=float).reshape(2,4)
                    assert v.min()>=0 and np.allclose(v.sum(axis=1),1.,atol=1e-10)
                    predictions[width]=v.tolist()
                rows.append(dict(ply=decisions[j//4],boards=int(boards),overflow=int(overflow),predictions=predictions))
            records.append(dict(id=spec["id"],side=side,seed=spec["seed"],eligible=decisions,stopped=stopped,
                                streamSHA256=hashlib.sha256(stream.encode()).hexdigest(),replay=sha(path),rows=rows))
    assert len(records)==100
    save("sealed-private-forecasts.json",dict(model=sha(OUT/"model.json"),source=sha(HERE/"private_probe.cpp"),
                                              design=sha(HERE/"private_design.md"),rows=records))

def grade():
    records=json.loads((OUT/"sealed-private-forecasts.json").read_bytes())["rows"]
    archive={s["id"]:(p,g) for s,p,g in cases()}
    counts=Counter()
    by_game=defaultdict(lambda:defaultdict(list))
    for seat in records:
        path,g=archive[seat["id"]]
        assert sha(path)==seat["replay"]
        counts["eligible"]+=len(seat["eligible"])
        counts["forecast"]+=len(seat["rows"])
        counts["seatsStopped"]+=bool(seat["stopped"])
        if g.get("failedSide"):
            counts["forfeitSeats"]+=1
            continue
        for r in seat["rows"]:
            y=CLASSES[g["result"]] if len(g["frames"])-1-r["ply"]<=6 else 0
            counts["large"]+=r["boards"]>=33
            counts["compressed"]+=r["overflow"]>0
            for width,probs in r["predictions"].items():
                v=np.array(probs)
                brier=np.square(v-np.eye(4)[y]).sum(axis=1)
                ll=-np.log(v[:,y].clip(1e-15))
                for cohort in (["all","large"] if r["boards"]>=33 else ["all"]):
                    by_game[(seat["seed"],seat["id"])][(cohort,width)].append(np.r_[brier,ll])
    report={}
    for cohort in ("all","large"):
        family=defaultdict(list)
        for (seed,_),rows in by_game.items():
            if (cohort,"1") in rows:
                family[seed].append(np.stack([np.mean(rows[cohort,w],axis=0) for w in ("1","8","32","128")]))
        x=np.stack([np.mean(pair,axis=0) for pair in family.values()])
        sample=np.random.default_rng(2200782).integers(len(x),size=(10000,len(x)))
        def effect(gain):
            return dict(mean=float(gain.mean()),paired95=np.quantile(gain[sample].mean(axis=1),[.025,.975]).tolist())
        report[cohort]=dict(families=len(family),scores=x.mean(axis=0).tolist(),
                            geometryOverCoarseAt128=effect(x[:,3,0]-x[:,3,1]),
                            geometry128Over32=effect(x[:,2,1]-x[:,3,1]),geometry128Over1=effect(x[:,0,1]-x[:,3,1]))
    save("private-forecast-audit.json",dict(counts=dict(counts),results=report))
    print(json.dumps(dict(counts=dict(counts),results=report)))

if __name__=="__main__":
    with compute_slot("Evaluate six-ply forecasts over private boards"):
        seal()
        grade()

