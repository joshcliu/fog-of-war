"""Reconcile offline danger labels with the actions submitted by the frozen v7 workers."""
from collections import Counter,defaultdict
from pathlib import Path
import random
import statistics
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.fit_move_risk import probability
from benchmarks.greek_gift_model.move_risk import choices,select
from benchmarks.greek_gift_model.prepare_defense import DESIGN,INPUT,LABELS,hash_file
from benchmarks.greek_gift_model.qualify_opening import DATA,OUT,compute_slot,read,save
from benchmarks.public_policy.private_stream import export_actor
import json


def interval(groups):
    rng=random.Random(553016)
    colors=(groups["white"],groups["black"])
    assert all(len(a)==40 for a in colors)
    values=sorted(statistics.fmean(rng.choices(colors[0],k=40)+rng.choices(colors[1],k=40)) for _ in range(4000))
    return [values[99],values[3899]]


def score():
    remote=ROOT/"results"/read(DESIGN)["id"]
    completed=read(remote/"result.json")
    assert completed["complete"] and completed["stage"]=="histories" and completed["returned"]==80
    plan=read(remote/"protocol.json")
    assert hash_file(LABELS)==plan["truthHash"] and hash_file(INPUT)==plan["hashes"][plan["wire"]]
    model=read(OUT/"private-defense-model.json")
    assert model["codeHashes"]["move_risk.py"]==hash_file(Path(__file__).with_name("move_risk.py"))
    wires,labels=read(INPUT),read(LABELS)
    rows=[];counts=defaultdict(Counter);outcomes=defaultdict(list);tactical=Counter();games=[]
    for gid,wire in wires.items():
        folder=remote/"histories"/gid
        assert read(folder/"spec.json")==dict(id=gid,turns=len(wire["turns"]))
        assert read(folder/"worker/execution.json")["returncode"]==0
        native=[json.loads(l) for l in (folder/"native.jsonl").read_text().splitlines()]
        accepted=read(folder/"accepted.json")
        features=export_actor(read(DATA/"replays"/(gid+".json")),wire["side"])
        assert len(native)==len(accepted)==len(features)==len(wire["turns"])
        overall=0
        for i,(n,a,features_row,t) in enumerate(zip(native,accepted,features,wire["turns"])):
            assert n["decision"]==i+1 and n["move"]==a["move"] and a["ply"]==t["ply"]
            assert n["move"] in features_row["features"]["legal"]
            tactical[n["decisionSource"]]+=1
        for d in labels[gid]:
            i=d["decision"]-1
            n=native[i];f=features[i]["features"];m=n["move"];hist=wire["turns"][i]["committed"]
            assert d["ply"]==f["ply"] and d["legal"]==f["legal"] and f["view"]==f["previousView"] and m in d["legal"]
            dead=set(d["loses"])
            forced=len(dead)==len(d["legal"])
            category="forced" if forced else ("attacked" if d["attacked"] else "quiet")
            cell=counts[category];cell["turns"]+=1
            cell["nativeFatal"]+=int(m in dead);cell["historicalFatal"]+=int(hist in dead)
            cell["search"]+=int(n["decisionSource"]=="search")
            policy=n.get("strategy",{})
            assert set(policy)<=set(d["legal"])
            if policy:
                assert abs(sum(policy.values())-1)<1e-5
            cell["nativeSafeSupport"]+=int(any(p>=.10 and a not in dead for a,p in policy.items()))
            if not forced and m in dead:
                cell["fatalWithSubstantialSafeAlternative"]+=int(any(p>=.10 and a not in dead for a,p in policy.items()))
                cell["fatalWithAnySafeSupport"]+=int(any(p>0 and a not in dead for a,p in policy.items()))
                cell["fatalFromFallback"]+=int(n["decisionSource"]!="search")
            if not model["qualified"]:
                continue
            p=probability(np.asarray(choices(f)),np.array(model["coef"]))
            risk=dict(zip(f["legal"],map(float,p)))
            candidate=select(m,policy,risk)
            saved=m in dead and candidate not in dead
            added=m not in dead and candidate in dead
            if not forced:
                overall+=int(saved)-int(added)
            cell["candidateFatal"]+=int(candidate in dead);cell["changed"]+=int(candidate!=m)
            cell["saves"]+=int(saved);cell["adds"]+=int(added)
            cell["flaggedNative"]+=int(risk[m]>=.25)
            if not forced and m in dead:
                cell["fatalNativeFlagged"]+=int(risk[m]>=.25)
            if d["attacked"] or candidate!=m or m in dead:
                rows.append(dict(id=gid,side=wire["side"],ply=d["ply"],category=category,native=m,
                    candidate=candidate,historical=hist,source=n["decisionSource"],roots=n.get("rootWorlds"),
                    positions=n.get("positions"),nativeRisk=risk[m],chosenRisk=risk[candidate],
                    nativeFatal=m in dead,candidateFatal=candidate in dead,carried=n.get("carriedWorlds"),
                    historicalFatal=hist in dead, historicalMass=policy.get(hist,0) if policy else None,
                    safeAlternatives=sum(a not in dead and v>0 for a,v in policy.items()),
                    searchFatalMass=sum(v for a,v in policy.items() if a in dead) if policy else None))
        outcomes[wire["side"]].append(overall)
        games.append(dict(id=gid,side=wire["side"],net=overall))
    summary=dict(counts=dict(counts),nativeSources=tactical,rows=rows,gameNets=games,completeGames=len(games),
                 safeReadout=bool(model["qualified"]))
    if model["qualified"]:
        nets=outcomes["white"]+outcomes["black"]
        ci=interval(outcomes)
        saved_games={r["id"] for r in rows if r["nativeFatal"] and not r["candidateFatal"]}
        gate=sum(nets)>=4 and len(saved_games)>=5 and counts["quiet"]["adds"]<=1 and ci[0]>0
        summary.update(netImmediateSaves=sum(nets),gamesWithAnySave=len(saved_games),interval=ci,
                       advanceToLiveForks=gate)
    save(OUT/"v7-private-defense-audit.json",summary)
    print({k:v for k,v in summary.items() if k not in ("rows","gameNets")})


if __name__=="__main__":
    with compute_slot("Compare frozen v7 and the private risk selector against referee labels"):
        score()
