"""Play and replay full clocked games of the two locked private policies against search."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot,audit as startup_audit
from benchmarks.correction_returns.study import execution,hardware,pins,roster_pins,verify
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_validation.contracts import command_for
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read,save
from research.full_menu_player import Player
from research.terminal_plan_player import load


def audit_player(p,g,replay,iso,metrics):
    frames=replay["frames"]; white=g["white"]; side="white" if white else "black"
    assert not replay.get("failedSide") and not replay["warnings"] and replay["reason"]!="Move limit reached"
    replay_truth(replay,dict(base=180.,increment=2.,maxPlies=1536))
    startup=audit_startup(replay)
    weight=ROOT/p["models"][g["model"]]
    actor=Seat(white,Player(ROOT/p["encoder"]),np.random.default_rng(g["seed"]),"plan",weights=load(weight))
    actor_moves=[];opp_moves=[];charges=Counter()
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        actor.history.observe(before[side])
        own=(ply%2==0)==white
        who=ply%2
        elapsed=before["clocks"][who]+2.-after["clocks"][who]
        assert -.000002<=elapsed<before["clocks"][who] and before["clocks"][1-who]==after["clocks"][1-who]
        charges["actor" if own else "opponent"]+=elapsed
        if own:
            move,_=actor.choose()
            assert move.uci()==after["move"]
            actor.history.tracker.record_move(move)
            actor_moves.append(move.uci())
        else:
            opp_moves.append(after["move"])
    events=replay["protocol"]["events"]
    assert [r["text"] for r in events if r["side"]==side and r["direction"]=="output"]==["ready"]+["move "+m for m in actor_moves]
    observed=[(r["ply"],r["text"]) for r in events if r["side"]==side and r["direction"]=="input"
              and len(r["text"])==64 and set(r["text"])<=set("?-PNBRQKpnbrqk")]
    assert observed==[(i,frames[i][side]) for i in range(len(actor_moves)*2-(1 if white else 0))]
    source=Counter()
    rows=[json.loads(l) for l in metrics.open() if l.strip()]
    assert [r["move"] for r in rows]==opp_moves
    for r in rows:source[str(r.get("source","unlabeled"))]+=1
    for color,first in (("white",0),("black",1)):
        freezes=[r for r in iso if r["side"]==color and r["operation"]=="freeze"]
        assert len(freezes)==1+len(range(first,len(frames)-1,2))
        for f in freezes:
            assert f["sampledRssBytes"]<8*1024**3 and all("T" in pr["state"] or "Z" in pr["state"] for pr in f["processes"])
    return dict(startup=startup,plies=len(frames)-1,verifiedPrivateDecisions=len(actor_moves),
                chargedSeconds=dict(charges),nativeSources=dict(source))


def play(p,index):
    g=p["games"][index]
    out=ROOT/p["output"]
    folder=out/g["id"]/"game"
    folder.mkdir()
    roster=read(ROOT/p["rosterPlan"])
    metrics=folder/"native.jsonl"
    actor=[str(ROOT/p["python"]),"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),
           "--encoder",str(ROOT/p["encoder"]),"--checkpoint",str(ROOT/p["models"][g["model"]]),"--seed",str(g["seed"])]
    if g["opponent"]=="release":
        native=[str(ROOT/p["nativePython"]),"-I","-S","-B",str(ROOT/p["payload"]/"launch.py"),
                "--seed",str(g["seed"]+1000000),"--metrics",str(metrics)]
    else:
        spec=roster["bots"][g["opponent"]]
        checkout=ROOT/roster["opponentCheckout"] if spec["kind"]=="bounded-misty" else ROOT
        native=command_for(checkout,spec,read(ROOT/roster["manifest"]),g["seed"]+1000000,metrics)
    cmds=[actor,native];names=[g["model"],g["opponent"]]
    if not g["white"]:cmds.reverse();names.reverse()
    save(folder/"commands.json",cmds)
    iso=[]
    bot=limited_bot(isolated_bot(referee.Bot,iso),out/"startup-slots",2,folder/"admission.jsonl",300)
    try:
        with patch.object(referee,"Bot",bot):
            replay=referee.run_match(*cmds,base=180.,increment=2.,max_plies=1536,match_id=g["id"],
                                      white_name=names[0],black_name=names[1])
    finally:
        save(folder/"isolation.json",iso)
    save(folder/"replay.json",replay)
    pts={"1-0":float(g["white"]),"0-1":float(not g["white"]),"1/2-1/2":.5}.get(replay["result"])
    save(folder/"score.json",dict(spec=g,points=pts,reason=replay["reason"],failedSide=replay.get("failedSide")))
    save(folder/"audit.json",audit_player(p,g,replay,iso,metrics))


def study(p,path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        files=pins(p);files.update(roster_pins(p));verify(files);save(out/"pins.json",files)
        hw=hardware(p);execution.LANES=hw["lanes"];save(out/"hardware.json",hw)
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch()
        def run(index,lane):
            folder=out/p["games"][index]["id"]
            rec=execution.run_logged([ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(index)],
                                     folder,lane,timeout=1800,slot_fd=fd)
            return dict(index=index,ok=rec["returncode"]==0 and (folder/"game/audit.json").exists())
        def publish(row):
            with (out/"progress.jsonl").open("a") as f:f.write(json.dumps(row)+"\n")
        for indices in (range(3),range(3,len(p["games"]))):
            rows=schedule(indices,hw["lanes"][:min(len(indices),len(hw["lanes"]))],run,publish)
            assert len(rows)==len(indices) and all(r['ok'] for r in rows),"See preserved game receipts"
        startup=startup_audit(sorted(out.glob("*/game/admission.jsonl")),2)
        assert startup["initializations"]==2*len(p["games"])
        verify(files)
        panel=defaultdict(dict)
        for g in p["games"]:
            row=read(out/g["id"]/"game/score.json")
            assert row["spec"]==g and not row["failedSide"]
            panel[g["opponent"]].setdefault(g["model"],{})[g["pair"],g["white"]]=row["points"]
        results={};passed=True
        for opp,v in panel.items():
            scores={k:sum(d.values()) for k,d in v.items()}
            diffs=[sum(v["reward"][i,c]-v["imitation"][i,c] for c in (True,False))/2 for i in range(12)]
            rng=np.random.default_rng(171810055)
            ci=np.quantile(np.asarray(diffs)[rng.integers(12,size=(10000,12))].mean(1),[.025,.975])
            results[opp]=dict(points=scores,denominator=24,paired95=ci.tolist())
            passed &= scores["reward"]>=15 and scores["reward"]>scores["imitation"]
        save(out/"result.json",dict(completed=len(p["games"]),scores=results,screenPass=bool(passed),startup=startup))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True);ap.add_argument("--game",type=int)
    args=ap.parse_args()
    p=read(args.plan)
    if args.game is None:study(p,args.plan.resolve())
    else:play(p,args.game)
