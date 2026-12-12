"""Measure whether redirected expansion changes the policy v6 actually plays."""
import argparse
from collections import defaultdict
import json
from math import isclose
from pathlib import Path
from statistics import mean, median

from benchmarks.v6_search_allocation.reply_audit import load_game


def distance(a, b):
    return .5 * sum(abs(a.get(m, 0.)-b.get(m, 0.)) for m in a.keys() | b.keys())


def distribution(row, legal):
    pi = row["strategy"]
    assert pi and pi.keys() <= legal and all(0. < x <= 1.+1e-10 for x in pi.values())
    assert isclose(sum(pi.values()), 1., abs_tol=1e-8) and row["move"] in pi
    return pi


def audit(panel):
    rows = []
    for file in sorted(panel.glob("terminal-*/result.json")):
        result = json.loads(file.read_text())
        if result["status"] != "complete":
            rows.append(dict(origin=file.parent.name, status=result["status"]))
            continue
        d=file.parent
        spec=json.loads((d/"spec.json").read_text())
        actions=json.loads((d/"boundary.json").read_text())["features"]["actions"]
        streams=defaultdict(list)
        for mode, tag, seed in spec["arms"]:
            streams[seed].append((mode,tag))
        proc={a["tag"]:a for a in result["arms"]}
        source=load_game(d/"origin.json.gz")["trace"]
        prefix=[r["move"] for r in source]
        assert len(prefix)==spec["ply"]
        for seed, branches in streams.items():
            arms={}
            for mode,tag in branches:
                receipt=proc[tag]
                game=load_game(d/(tag+".json.gz"))
                assert receipt["outcome"]==game["outcome"] and receipt["futureStreamsSynchronized"]
                trace=game["trace"]
                assert [r["move"] for r in trace[:len(prefix)]]==prefix
                row=trace[len(prefix)]
                assert row["move"]==receipt["choice"] and row["decisionSource"]=="search"
                name="repeat" if mode=="native" and "repeat" in tag.lower() else mode
                assert name not in arms
                arms[name]=dict(policy=distribution(row, set(actions)),choice=row["move"],target=row.get("targetMove",""),
                                work=receipt["activated"],seconds=receipt["clockCost"],points=game["outcome"]["result"])
            assert set(arms)=={"native","repeat","leader","challenger"}
            a,b=arms["native"],arms["repeat"]
            measures={}
            for k in ("leader","challenger"):
                arm=arms[k]
                t=arm["target"]
                assert t in actions and arm["work"]>0
                pi=arm["policy"]; controls=(a["policy"],b["policy"])
                mass=mean(c.get(t,0) for c in controls)
                measures[k]=dict(target=t,targetCompleted=arm["work"],boundaryMass=actions[t][0],
                                 targetInPolicy=t in pi,targetProbability=pi.get(t,0.),controlTargetProbability=mass,
                                 targetDelta=pi.get(t,0.)-mass,meanDistance=mean(distance(c,pi) for c in controls),
                                 targetPlayed=arm["choice"]==t,
                                 movedWithBothControlsAgreeing=a["choice"]==b["choice"] and arm["choice"]!=a["choice"])
            rows.append(dict(origin=d.name,status="complete",stream=seed,arm=arms,measures=measures,
                             repeatDistance=distance(a["policy"],b["policy"]),controlChoicesAgree=a["choice"]==b["choice"]))
    eligible=[r for r in rows if r["status"]=="complete"]
    output=dict(streams=len(eligible),origins=len({r["origin"] for r in eligible}),
                ordinaryRepeatMeanDistance=mean(r["repeatDistance"] for r in eligible),
                ordinaryRepeatIdenticalDistribution=sum(r["repeatDistance"]<1e-9 for r in eligible),
                controlsChoseSameMove=sum(r["controlChoicesAgree"] for r in eligible),byMode={})
    for k in ("leader","challenger"):
        data=[r["measures"][k] for r in eligible]
        output["byMode"][k]=dict(medianCompletedTargetExpansions=median(d["targetCompleted"] for d in data),
                                  meanDistanceToControls=mean(d["meanDistance"] for d in data),
                                  tookTargetMove=sum(d["targetPlayed"] for d in data),
                                  targetSurvivedPurification=sum(d["targetInPolicy"] for d in data),
                                  movedWithBothControlsAgreeing=sum(d["movedWithBothControlsAgreeing"] for d in data),
                                  meanChangeInTargetProbability=mean(d["targetDelta"] for d in data))
    return dict(summary=output,rows=rows,scope="Descriptive first-turn mechanism audit. Distances compare the final published action distributions. Target probability can rise or fall when an action is investigated. Terminal outcomes play no part in selection.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("panel",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    result=audit(args.panel)
    with args.output.open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(json.dumps(result["summary"],indent=2))
