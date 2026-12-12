"""Classify king-capture losses against what the deployed actor could see before moving."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save


def run(name):
    source=ROOT/("results/sketch5-paired-rollouts-2026-11-14-"+name)
    assert (source/"gate.json").exists()
    losses=[]
    for d in sorted(source.glob("population-*/game")):
        s=read(d/"summary.json")
        if s["score"]!=0:
            continue
        rows=[json.loads(l) for l in (d/"candidate.jsonl").read_text().splitlines()]
        row=rows[-1]
        replay=read(d/"replay.json")
        ply=row["ply"];seat=s["color"];white=(seat=="white")
        b=FowBoard();reps=Counter({position_key(b):1})
        for frame in replay["frames"][1:ply+1]:
            b.push_uci(frame["move"]);reps[position_key(b)]+=1
        private=replay["frames"][ply][seat]
        assert observation(b,white)==private and b.turn==white
        risk=row["kingGuard"] or {}
        record=dict(game=s["id"],side=seat,reason=s["reason"],source=row["source"],ply=ply,move=row["move"],
                    belief=row["currentWorlds"],roots=len(set(row["roots"])), switched=bool((row.get("rolloutChoice") or {}).get("applied")),
                    guardCount=risk.get("counts",{}).get(row["move"]),hiddenSquares=private.count("?"))
        lossResult="0-1" if white else "1-0"
        alternatives=[]
        for move in fow_moves(b):
            x=b.copy(stack=False);x.push(move);rep=reps.copy();rep[position_key(x)]+=1;end=outcome(x,rep)
            lost=end==(lossResult,"King capturable")
            if move.uci()==row["move"]:
                record["immediatelyExposed"]=lost
                if lost:
                    targets=x.attackers(not white,x.king(white))
                    record["attackers"]=[dict(square=chess.square_name(k),visibleBefore=private[k]!="?",piece=x.piece_at(k).symbol()) for k in targets]
            if not lost:
                alternatives.append(move.uci())
        record["alternativesAvoidingImmediateCapture"]=alternatives
        if alternatives and record["guardCount"] and record["guardCount"][1]:
            lower=[m for m,(n,danger) in risk["counts"].items()
                   if n==risk["worlds"] and danger<record["guardCount"][1]]
            best=min(lower,key=lambda m:(risk["counts"][m][1],-risk["values"].get(m,float("-inf")),m),default=None)
            record["lowerRiskAlternativesAvoidingCapture"]=[m for m in lower if m in alternatives]
            record["leastRiskMove"]=best
            record["leastRiskMoveAvoidsCapture"]=best in alternatives
        losses.append(record)
    direct=[r for r in losses if r["immediatelyExposed"]]
    preventable=[r for r in direct if r["alternativesAvoidingImmediateCapture"]]
    summary=dict(losses=len(losses), immediate=len(direct),unavoidableInFinalPosition=len(direct)-len(preventable),
                 avoidable=len(preventable),avoidableWithEmptyBelief=sum(not r["belief"] for r in preventable),
                 avoidableAfterSwitch=sum(r["switched"] for r in preventable),
                 avoidableWithObservedRisk=sum(bool(r["guardCount"] and r["guardCount"][1]) for r in preventable),
                 avoidableWithZeroObservedRisk=sum(bool(r["guardCount"] and r["guardCount"][0] and not r["guardCount"][1]) for r in preventable),
                 avoidableWithAnyHiddenAttacker=sum(any(not a["visibleBefore"] for a in r["attackers"]) for r in preventable))
    summary["avoidableWithSaferMoveIdentifiedByRiskScan"]=sum(bool(r.get("lowerRiskAlternativesAvoidingCapture")) for r in preventable)
    summary["avoidableWhereLeastRiskMoveSurvives"]=sum(r.get("leastRiskMoveAvoidsCapture",False) for r in preventable)
    save(ROOT/("results/paired-rollouts-"+name+"-loss-rank-audit.json"),dict(summary=summary,games=losses))
    print(json.dumps(summary))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("version",choices=("rc1","rc2"))
    name=p.parse_args().version
    with compute_slot("review final private decisions for "+name):run(name)

