"""Estimate capture preference with an optional within-game private observation history."""
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from math import log
from pathlib import Path
import json
import random
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.scouting_value.study import read, save

PLAN=ROOT/"benchmarks/plans/local-observed-capture-style-2026-11-15-v1.json"
WORTH={"p":1,"n":3,"b":3,"r":5,"q":9,"k":32}
COLORS=("white","black")


def game_data(item):
    buf=(ROOT/item["path"]).read_bytes()
    assert sha256(buf).hexdigest()==item["sha256"]
    r=json.loads(buf)
    frames=r["frames"]
    streams={c:Stream(c) for c in COLORS}
    recent={c:deque(maxlen=6) for c in COLORS}
    events=[]
    trajectory=[]
    for t,(prev,after) in enumerate(zip(frames,frames[1:])):
        i=t%2
        actor=COLORS[i]
        observer=COLORS[1-i]
        features={c:streams[c].observe(prev[c],prev["clocks"][idx]) for idx,c in enumerate(COLORS)}
        f=features[actor]
        values={}
        for m in f["legal"]:
            a=ord(m[0])-97+8*(int(m[1])-1)
            b=ord(m[2])-97+8*(int(m[3])-1)
            target=f["view"][b].lower()
            assert target!="?"
            ep=(b==f["ep"] and f["view"][a].lower()=="p" and a%8!=b%8 and target=="-")
            values[m]=1 if ep else WORTH.get(target,0)
        maximum=max(values.values())
        reply=after["move"]
        if len(recent[observer])==6 and 0<maximum<32:
            count=sum(v==maximum for v in values.values())
            if count<len(values):
                share=count/len(values)
                state=(min(t//24,3),maximum,0 if share<.1 else 1 if share<.25 else 2)
                style=min(sum(recent[observer]),3)
                events.append((state,style,int(values[reply]==maximum),share))
        streams[actor].record(reply)
        # At the time we observe this transition the move has already happened.
        # Our own piece count is visible even if the capturer is hidden.
        pieces="PNBRQK" if observer=="white" else "pnbrqk"
        loss=sum(prev[observer].count(p)-after[observer].count(p) for p in pieces)
        assert loss in (0,1) and bool(loss)==(values[reply]>0)
        recent[observer].append(loss)
        trajectory.append(reply)
    pair="|".join(sorted([item["whitePlayerId"],item["blackPlayerId"]]))
    return dict(id=item["id"],pair=pair,path=sha256(" ".join(trajectory).encode()).hexdigest(),events=events)


def fit(games):
    static=defaultdict(Counter)
    adaptive=defaultdict(Counter)
    overall=Counter()
    for game in games:
        for state,style,taken,_ in game["events"]:
            static[state][taken]+=1
            adaptive[state+(style,)][taken]+=1
            overall[taken]+=1
    return overall,static,adaptive


def estimate(counts, prior, amount):
    return (counts[1]+amount*prior)/(sum(counts.values())+amount)


def score(games, model):
    prior,static,adaptive=model
    # Equal-matchup weights preserve the evaluation unit used by the registered split.
    by_pair=defaultdict(list)
    totals=Counter()
    by_style=defaultdict(Counter)
    for game in games:
        for state,style,taken,share in game["events"]:
            fixed=estimate(static[state],estimate(prior,.5,2),40)
            varying=estimate(adaptive[state+(style,)],fixed,40)
            baseline=(1+share)/2
            def loss(p):
                return -log(p if taken else 1-p)
            by_pair[game["pair"]].append((loss(baseline)-loss(fixed),loss(fixed)-loss(varying)))
            totals["offers"]+=1;totals["taken"]+=taken; totals["staticPrediction"]+=fixed
            totals["halfMixPrediction"]+=baseline
            by_style[style]["offers"]+=1;by_style[style]["taken"]+=taken
    per_pair={k:[mean(a) for a in zip(*v)] for k,v in by_pair.items()}
    rng=random.Random(1266991)
    values=list(per_pair.values())
    draws=[[],[]]
    for _ in range(5000):
        sample=rng.choices(values,k=len(values))
        for i in range(2): draws[i].append(mean(v[i] for v in sample))
    stats=[]
    for i,d in enumerate(draws):
        d.sort()
        stats.append(dict(gain=mean(v[i] for v in values),paired95=[d[124],d[4874]]))
    return dict(games=len(games),matchups=len(values),totals=totals,byPriorCaptures=by_style,
                staticVsHalfMix=stats[0],historyVsStatic=stats[1],byMatchup=per_pair)


def main():
    p=read(PLAN)
    for name,digest in p["pins"].items():assert sha256((ROOT/name).read_bytes()).hexdigest()==digest
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    manifest=read(ROOT/p["manifest"])
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"]
    games=sorted(manifest["games"],key=lambda e:e["id"])
    data=defaultdict(list)
    seen=set()
    with ProcessPoolExecutor(4) as pool:
        for game in pool.map(game_data,games,chunksize=10):
            if game["path"] in seen:continue
            seen.add(game["path"])
            n=int(sha256(("scout-style-v1:"+game["pair"]).encode()).hexdigest(),16)%10
            split="train" if n<6 else "validation" if n<8 else "test"
            data[split].append(game)
    model=fit(data["train"])
    def counts_table(d):
        return {"|".join(map(str,k)):[v[0],v[1]] for k,v in d.items()}
    save(out/"model.json",dict(overall=[model[0][0],model[0][1]],static=counts_table(model[1]),history=counts_table(model[2])))
    report={s:score(data[s],model) for s in ("train","validation","test")}
    def passes(field):
        return all(report[s][field]["gain"]>=.004 and report[s][field]["paired95"][0]>0
                   for s in ("validation","test"))
    result=dict(games=len(games),unique=len(seen),summary=report,staticPass=passes("staticVsHalfMix"),
                adaptivePass=passes("historyVsStatic"))
    save(out/"result.json",result)
    for s,v in report.items():
        print(s,v["games"],v["matchups"],v["totals"],v["staticVsHalfMix"],v["historyVsStatic"],flush=True)
    print(result["staticPass"],result["adaptivePass"])


if __name__=="__main__":
    with compute_slot("measure privately observable opponent capture tendency on archived top-20 games"):
        main()
