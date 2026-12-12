"""Postgame truth-only audit. Neither proposed move receives this information in play."""
from pathlib import Path
from collections import Counter
import json
from referee import FowBoard, fow_moves, position_key, observation, outcome

def inspect(directory):
 totals=Counter(); examples=[]
 for d in sorted(directory.glob("population-*/game")):
  if not (d/"audit.json").exists():continue
  s=json.loads((d/"summary.json").read_text()); frames=json.loads((d/"replay.json").read_text())["frames"]
  rows={v["ply"]:v for v in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
  b=FowBoard(); reps=Counter({position_key(b):1})
  for ply,after in enumerate(frames[1:]):
   row=rows.get(ply);t=(row or {}).get("rolloutChoice") or {}
   if t.get("applied"):
    assert after["move"]==row["move"] and observation(b,b.turn)==frames[ply][s["color"]]
    group="risk" if row["kingGuard"]["counts"][row["move"]][1]>0 else "zero"
    totals[group+"Switches"]+=1
    loss=[]
    for action in (t["original"],t["alternative"]):
     x=b.copy(stack=False);x.push_uci(action);rr=reps.copy();rr[position_key(x)]+=1
     end=outcome(x,rr);loss.append(bool(end and end[1]=="King capturable"))
    category=("bothExposed" if all(loss) else "exposureCaused" if loss[1] else "exposureAvoided" if loss[0] else "neither")
    totals[group+category]+=1
    if loss[0]!=loss[1]:
     examples.append(dict(game=s["id"],ply=ply,original=t["original"],selected=row["move"],group=group,category=category,nativeRisk=[row["kingGuard"]["counts"][k] for k in (t["original"],t["alternative"])]))
   b.push_uci(after["move"]);reps[position_key(b)]+=1
 return dict(games=sum(1 for _ in directory.glob("population-*/game/audit.json")),counts=dict(totals),examples=examples)


