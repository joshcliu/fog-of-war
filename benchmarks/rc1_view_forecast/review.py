"""Verify private inputs, source provenance, and recompute scores from immutable Linux forecasts."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean
import gzip
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.paper_clock.study import sha,save

def read(path):return json.loads(path.read_text())


def main(out):
    p=read(out/"protocol.json");roster=read(out/"selection.json")
    assert p==read(ROOT/"benchmarks/plans"/(out.name+".json")) and roster==read(ROOT/p["roster"])
    assert all(sha(ROOT/f)==digest for f,digest in p["hashes"].items())
    assert all(sha(ROOT/f)==digest for f,digest in p["remoteHashes"].items() if (ROOT/f).is_file())
    from zipfile import ZipFile
    from hashlib import sha256
    with ZipFile(ROOT/p["package"]) as z:assert sha256(z.read("bin/stockfish14")).hexdigest()==p["remoteHashes"][p["engine"]]
    recs=[json.loads(l) for l in (out/"receipts.jsonl").read_text().splitlines()]
    assert len(recs)==len({r["id"] for r in recs})==48 and all(r["ok"] for r in recs)
    receipts={r["id"]:r for r in recs};lanes=list(map(tuple,read(out/"allocation.json")["lanes"]))
    assert all(len(l)==4 for l in lanes) and len(set(sum((list(l) for l in lanes),[])))==4*len(lanes)
    labels=read(out/"labels.json");scores=read(out/"summary.json")
    gains=[];cases=[];aliases=("gadget","prior","uniformRoots","uniformBelief","blend")
    budgets=[];informative=Counter();surprises=defaultdict(Counter);largest=[]
    for c in roster:
        d=out/c["panel"]/c["game"];sealed=read(d/"sealed.json")
        assert receipts[c["panel"]+"/"+c["game"]]["hash"]==sha(d/"sealed.json")
        assert c==sealed["case"]==read(d/"case.json")
        worker=read(d/"worker/execution.json");placement=tuple(read(d/"worker/command.json")["cpuLane"])
        assert worker["returncode"]==0 and placement in lanes
        budgets.append(worker["peakProcessTreeRssBytes"])
        with gzip.open(ROOT/c["dir"]/"replay.json.gz","rt") as f:g=json.load(f)
        frames=g["frames"];seat=c["seat"];side=c["side"]
        assert read(ROOT/c["dir"]/"receipt.json")["roles"][seat]=="reserve"
        packets=read(d/"private-packets.json")
        assert len(packets)==max(c["turns"])==len(sealed["prefix"])
        for t,packet in enumerate(packets,1):
            ply=2*(t-1)+seat
            context={"turn":t,"bank":frames[ply]["clocks"][seat],"previous":"-" if t==1 else frames[ply-1]["move"],
                     "views":[frames[j][side] for j in range(0 if t==1 else ply-1,ply+1)]}
            if t in c["turns"]:context["action"]=frames[ply+1]["move"]
            assert packet==context
        assert len({r["turn"] for r in sealed["forecasts"]})==len(sealed["forecasts"])
        rr=labels[c["game"]+"/"+c["panel"]];received=[];truthboard=referee.FowBoard()
        assert rr["hash"]==sha(d/"sealed.json") and rr["replay"]==sha(ROOT/c["dir"]/"replay.json.gz")
        for q,lab in zip(sealed["forecasts"],rr["forecasts"],strict=True):
            t=q["turn"];ply=2*(t-1)+seat
            while len(truthboard.move_stack)<ply+1:
                truthboard.push_uci(frames[len(truthboard.move_stack)+1]["move"])
            truth=referee.observation(truthboard,side=="white")
            assert truth==frames[ply+1][side]==lab["observed"] and q["action"]==packets[t-1]["action"]
            native=sealed["prefix"][t-1]
            assert native["overflowUpdates"]==0 and 0<native["positions"]<=65536 and native["choice"]==q["native"]
            distributions=q["p"];cols={view:row+[(row[0]+row[1])*.5] for view,row in distributions.items()}
            valid=[row for row in cols.values() if row[3]>0]
            assert all(len(view)==64 and len(row)==5 and min(row)>=0 for view,row in cols.items())
            assert all(abs(sum(x[k] for x in cols.values())-1.)<1e-7 for k in range(5))
            density=cols[truth]
            assert density[3]>0 and density==lab["probability"]
            brier=[1.-2*density[k]+sum(row[k]**2 for row in cols.values()) for k in range(5)]
            assert max(abs(x-y) for x,y in zip(brier,lab["brier"]))<1e-8
            gain=brier[0]-brier[4];received.append(brier);largest.append((gain,c["game"],t))
            if len(valid)>1:
                informative[c["panel"]]+=1
                for i,name in enumerate(aliases):
                    surprises[name]["exactZero"]+=density[i]==0
                    surprises[name]["underOnePercent"]+=density[i]<.01
        if received:
            errors=list(map(mean,zip(*received)));gains.append(errors[0]-errors[4]);cases.append(dict(panel=c["panel"],errors=errors))
    rng=random.Random(916197); interval=sorted(mean(rng.choices(gains,k=len(gains))) for _ in range(10000))
    assert abs(mean(gains)-scores["gain"])<1e-9 and max(abs(x-y) for x,y in zip(scores["paired95"],(interval[249],interval[9749])))<1e-9
    for panel,s in scores["panels"].items():
        errors=[r["errors"] for r in cases if r["panel"]==panel]
        for k,name in enumerate(aliases):assert abs(mean(e[k] for e in errors)-s["brier"][name])<1e-9
    assert scores["advance"]==(len(cases)>=36 and scores["decisions"]>=85 and mean(gains)>=.01 and interval[249]>0 and sum(s["gain"]>0 for s in scores["panels"].values())>=2)
    result=dict(verified=48,decisions=scores["decisions"],informative=informative,surprises=surprises,largestBenefit=max(largest),largestCost=min(largest),
                peakWorkerGiB=max(budgets)/2**30,source=sha(Path(__file__)),summary=sha(out/"summary.json"))
    save(ROOT/"results/local-rc1-view-forecast-review-2026-11-19.json",result)
    print(json.dumps(result))

if __name__=="__main__":main(Path(sys.argv[1]).resolve())
