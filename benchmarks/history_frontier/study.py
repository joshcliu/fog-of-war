"""Matched 2×2 Fogitos screen against the same frozen opponent, including its self-play cell."""
import argparse
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__=="__main__":
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")

from benchmarks.compute_slot import compute_slot
from benchmarks.history_frontier.build import ARMS, archives
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import activation as stock_counts, audited_result
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint import study as parent
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read, save, sha, unpack


def activation(rows,arm):
    counts=Counter(stock_counts(rows,"release"))
    for row in rows:
        assert len(row["roots"])<=32
        assert ("historyWeight" in row)==(arm in ("weight","both"))
        assert ("deepFrontier" in row)==(arm in ("deep","both"))
        if "historyWeight" in row:
            w=row["historyWeight"]
            assert 0<=w["depth"]<=w["events"]==row["endpoint"] and 0<=w["particles"]<=96
            assert not w["passes"] or (w["particles"]>0 and w["events"]==w["depth"])
            counts["weightedTurns"]+=int(w["passes"]>0)
            counts["filterCurrent"]+=int(w["events"]==w["depth"] and w["particles"]>0)
        if "deepFrontier" in row:
            steps,rewinds,old,banks=row["deepFrontier"]
            assert 0<=old<=262144 and 0<=banks<=4
    if arm in ("deep","both"):
        counts["interleaves"]=rows[-1]["deepFrontier"][0]
        counts["rewinds"]=rows[-1]["deepFrontier"][1]
    return dict(counts)


def summarize(plan,rows):
    cells=defaultdict(dict)
    active=Counter()
    totals=defaultdict(Counter)
    for g in rows:
        if g["stage"]!="population":
            continue
        arm=g["arm"]
        key=g["seed"],g["color"]
        assert key not in cells[arm]
        cells[arm][key]=g["score"]
        stats=read(ROOT/plan["output"]/arm/g["id"]/"game/activation.json")
        totals[arm].update(stats)
        for k in ("weightedTurns","interleaves"):
            active[arm+"-"+k]+=int(stats.get(k,0)>0)
    assert all(len(c)==24 and set(c)==set(cells["release"]) for c in cells.values()) and len(cells)==4
    effects={}
    for name,terms in {"weightAlone":{"weight":1,"release":-1},"deepAlone":{"deep":1,"release":-1},
                       "bothVsRelease":{"both":1,"release":-1},
                       "interaction":{"both":1,"weight":-1,"deep":-1,"release":1}}.items():
        paired={s:sum(f*cells[a][s,c]/2 for a,f in terms.items() for c in ("white","black")) for s,_ in cells["release"]}
        effects[name]=interval(paired)
    points={a:sum(c.values()) for a,c in cells.items()}
    eligible=[a for a in ARMS if points[a]>=15 and
              (a=="deep" or active[a+"-weightedTurns"]>=4) and (a=="weight" or active[a+"-interleaves"]>=4)]
    return dict(pointsOutOf24=points,perGamePointEffects=effects,activationGames=dict(active),
                telemetry={a:dict(c) for a,c in totals.items()},eligible=eligible)


def study(plan,path):
    work=ROOT/".build"/plan["id"]
    with compute_slot(plan["id"]+" build"):
        work.mkdir(exist_ok=False)
        for filename,h in {**plan["hashes"],**plan["remoteHashes"]}.items():
            assert sha(ROOT/filename)==h,filename
        parent_zip=ROOT/plan["archives"]["release"]
        unpack(parent_zip,work/"release",plan["remoteHashes"][plan["archives"]["release"]])
        archives(plan,parent_zip,work)
        for arm in ("weight","deep"):
            name=str((work/(arm+".zip")).relative_to(ROOT))
            plan["archives"][arm]=name
            plan["remoteHashes"][name]=sha(ROOT/name)

    def qualify(p,out):
        digest=sha(work/"both.zip")
        for arm in ARMS:
            shutil.copyfile(work/(arm+".zip"),out/(arm+".zip"))
        unpack(out/"both.zip",out/"both/package",digest)
        receipts={}
        for arm in ("release",*ARMS):
            pkg=out/arm/"package"
            cmd=[ROOT/p["python"],"-B",Path(__file__).with_name("qualify.py"),pkg,arm]
            mechanics=json.loads(subprocess.check_output(cmd,text=True,timeout=160))
            details=wire(ROOT/p["python"],pkg,out/(arm+"-wire.jsonl"),p["wireSeed"])
            row,=parent.metrics(out/(arm+"-wire.jsonl"))
            activation([row],arm)
            receipts[arm]=dict(mechanics=mechanics,wire=details,opening=[row[k] for k in ("move","roots","digest")])
        assert len({json.dumps(r["opening"]) for r in receipts.values()})==1
        result=dict(archive=digest,arms=receipts,archives={a:sha(out/(a+".zip")) for a in ARMS})
        save(out/"qualification.json",result)
        return result
    matches.run(plan,path,"both","both.zip",qualify,lambda rows:summarize(plan,rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    protocol=read(args.plan)
    if args.game is None:
        study(protocol,args.plan.resolve())
    else:
        with patch.object(roster_match,"closed_audit",audited_result),patch.object(parent,"activation",activation):
            parent.game(protocol,args.game)
