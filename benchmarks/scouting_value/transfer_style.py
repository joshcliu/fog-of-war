"""Evaluate the frozen arena capture rates on five historical bot policies."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
from math import log
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.scouting_value.study import checksum,read,save
from benchmarks.scouting_value.capture_rates import CaptureRates

PLAN=ROOT/"benchmarks/plans/local-capture-rate-transfer-2026-11-15-v1.json"
MODEL=None


def initialize(model):
    global MODEL
    MODEL=CaptureRates(model)


def inspect(spec):
    path,seed,seat,identity=spec
    replay=read(path)
    rows=[]
    for pair in export_actor(replay,seat):
        f=pair["features"]
        if f["ply"]<12:continue
        view=f["view"]
        worth={}
        for name in f["legal"]:
            m=chess.Move.from_uci(name)
            symbol=view[m.to_square].lower()
            assert symbol!="?"
            ep=(m.to_square==f["ep"] and view[m.from_square].lower()=="p" and m.from_square%8!=m.to_square%8 and symbol=="-")
            worth[name]=1 if ep else {"p":1,"n":3,"b":3,"r":5,"q":9,"k":32,"-":0}[symbol]
        maximum=max(worth.values())
        top=sum(v==maximum for v in worth.values())
        if maximum in (0,32) or top==len(worth):continue
        taken=int(worth[pair["target"]]==maximum)
        mass=MODEL.distribution(f["ply"],worth)
        group=sum(mass[m] for m in mass if worth[m]==maximum)
        baseline=(1+top/len(worth))/2
        def loss(p):return -log(p if taken else 1-p)
        rows.append((taken,group,baseline,loss(baseline)-loss(group),loss(MODEL.prior)-loss(group)))
    return dict(file=str(path),seed=seed,seat=seat,actor=identity,offers=len(rows),
                sums=[sum(v[i] for v in rows) for i in range(5)])


def report(rows):
    by_seed=defaultdict(list)
    for r in rows:by_seed[r["seed"]].append(r)
    clusters=[]
    for items in by_seed.values():
        n=sum(r["offers"] for r in items)
        if n:clusters.append([sum(r["sums"][i] for r in items)/n for i in range(5)])
    rng=random.Random(1266997)
    bounds=[[],[]]
    for _ in range(5000):
        sample=rng.choices(clusters,k=len(clusters))
        for i in (3,4):bounds[i-3].append(mean(v[i] for v in sample))
    for b in bounds:b.sort()
    total=sum(r["offers"] for r in rows)
    return dict(seats=len(rows),seeds=len(clusters),offers=total,
                observed=sum(r["sums"][0] for r in rows)/total, predicted=sum(r["sums"][1] for r in rows)/total,
                halfMix=sum(r["sums"][2] for r in rows)/total,
                overHalf=dict(gain=mean(v[3] for v in clusters),paired95=[bounds[0][124],bounds[0][4874]]),
                overConstant=dict(gain=mean(v[4] for v in clusters),paired95=[bounds[1][124],bounds[1][4874]]))


def main():
    p=read(PLAN)
    for n,h in p["pins"].items(): assert checksum(ROOT/n)==h
    out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    model=read(ROOT/p["model"])
    inputs=[]
    for path in p["cohorts"]:
        roster=read(ROOT/path)
        assert roster["archiveSha256"]==p["frozenSha256"]
        for g in roster["games"]:
            if g["stage"]!="population":continue
            d=Path(roster["output"])/g["id"]/"game"
            assert read(d/"audit.json")["passed"]
            for side in ("white","black"):
                inputs.append((d/"replay.json",g["seed"],side,"release" if side==g["color"] else g["opponent"]))
    with ProcessPoolExecutor(3,initializer=initialize,initargs=(model,)) as pool:rows=list(pool.map(inspect,inputs))
    save(out/"seats.json",rows)
    chosen=sorted({r["actor"] for r in rows})
    groups={k:report([r for r in rows if r["actor"]==k]) for k in chosen}
    passed=all(v["overHalf"]["paired95"][0]>0 and v["overConstant"]["gain"]>0 for v in groups.values())
    save(out/"result.json",dict(groups=groups,passed=passed))
    print(groups,passed)


if __name__=="__main__":
    with compute_slot("measure transfer of frozen public-game capture probabilities"):
        main()
