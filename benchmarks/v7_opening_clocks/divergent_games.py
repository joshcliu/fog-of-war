"""Attribute the first change in a paired match to its moving seat."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, read, save
from referee import FowBoard, make_frame


def data(folder,spec):
    with gzip.open(folder/"replay.json.gz","rt") as f:
        replay=json.load(f)
    score=read(folder/"audited.json")
    side=spec["color"]
    assert spec==read(folder/"spec.json") and replay["id"]==spec["id"]
    assert replay["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
    res=replay["result"]; assert res in ("1-0","0-1","1/2-1/2")
    points=.5 if res=="1/2-1/2" else float((res=="1-0")== (side=="white"))
    assert points==score["points"]
    with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
        turns=[json.loads(line) for line in f]
    return replay,points,turns


def compare(study,pair):
    ordinary,active=[pair[arm] for arm in ("off","reserve-clock")]
    color=active["color"];seat=int(color=="black")
    assert all(ordinary[k]==active[k] for k in ("opponent","seed","color","whiteSeed","blackSeed"))
    a,score_a,trace_a=data(study/"match"/ordinary["id"],ordinary)
    b,score_b,trace_b=data(study/"match"/active["id"],active)
    result=dict(opponent=active["opponent"],color=color,seed=active["seed"],off=ordinary["id"],
                reserve=active["id"],points=[score_a,score_b])
    board=FowBoard()
    for i,(fa,fb) in enumerate(zip(a["frames"][1:],b["frames"][1:])):
        prior_a=a["frames"][i];prior_b=b["frames"][i]
        assert prior_a["ply"]==prior_b["ply"]==i
        assert all(prior_a[k]==prior_b[k] for k in ("white","black","board","move"))
        reproduced=make_frame(board,prior_a["clocks"],prior_a["move"])
        assert all(reproduced[k]==prior_a[k] for k in ("white","black","board","ply"))
        m,n=fa["move"],fb["move"]
        if m!=n:
            focal=seat==i%2
            result.update(ply=i,first="focal" if focal else "opponent",moves=[m,n],
                          immediateKingLoss=[],capture=[])
            for act in (m,n):
                mv=board.parse_uci(act)
                result["capture"].append(board.is_capture(mv))
                actor=board.turn
                board.push(mv)
                result["immediateKingLoss"].append(board.king(not actor) is not None and board.is_attacked_by(not actor,board.king(actor)))
                board.pop()
            if focal and i//2<min(len(trace_a),len(trace_b)):
                off,on=trace_a[i//2],trace_b[i//2]
                assert off["move"]==m and on["move"]==n
                for before, row in ((prior_a,off),(prior_b,on)):
                    assert abs(before["clocks"][seat]-row["bank"])<.0001
                result.update(sources=[off["decisionSource"],on["decisionSource"]],
                              bank=[off["bank"],on["bank"]], added=on.get("clockAdded"), offMass=off.get("strategy",{}).get(n,0),
                              expansions=[off.get("expansions"),on.get("expansions")])
            return result
        board.push(board.parse_uci(m))
    return dict(result,first="identical" if len(a["frames"])==len(b["frames"]) else "one game ended first")


def summarize(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r["first"]].append(r)
    out={}
    for k,g in groups.items():
        before,after=map(list,zip(*(r["points"] for r in g)))
        out[k]=dict(count=len(g),off=sum(before),reserve=sum(after),gained=sum(b>a for a,b in zip(before,after)),
                    lost=sum(b<a for a,b in zip(before,after)))
        if k=="focal":
            normal=[r for r in g if r.get("sources")==["search","search"]]
            grants=[r["added"] for r in normal]
            out[k].update(normal=len(normal), medianOwnMove=median(r["ply"]//2+1 for r in g),
                         medianAdded=median(grants) if grants else None, positiveGrants=sum(v>.001 for v in grants),
                         activeChoicePreviouslyZero=sum(r["offMass"]==0 for r in normal),
                         offImmediatelyLoses=sum(r["immediateKingLoss"][0] for r in g),
                         reserveImmediatelyLoses=sum(r["immediateKingLoss"][1] for r in g))
    return out


def audit(label):
    study=ROOT/"results"/label
    feed=(study/"match-closed.jsonl").read_bytes()
    roster=read(study/"match-roster.json")
    specs={r["id"]:r for r in roster}
    groups=defaultdict(dict); errors=[]
    for line in feed.splitlines():
        item=json.loads(line)
        if not item["ok"]:
            errors.append(item); continue
        row=item["row"]
        spec=specs[row["id"]]
        group=groups[spec["opponent"],spec["seed"],spec["color"]]
        assert spec["arm"] not in group
        group[spec["arm"]]=spec
    pairs=[compare(study,pair) for _,pair in sorted(groups.items()) if len(pair)==2]
    stamp=sha256(feed).hexdigest()
    result=dict(complete=sum(len(g) for g in groups.values()),pairs=len(pairs),errors=len(errors),summary=summarize(pairs))
    save(study/f"first-divergence-{len(feed.splitlines())}-{stamp[:8]}.json",dict(cases=pairs,receipt=stamp,**result))
    print(label,json.dumps(result))


if __name__=="__main__":
    with compute_slot("Replay both clocks until their first differing move"):
        for name in sys.argv[1:]:
            audit(name)
