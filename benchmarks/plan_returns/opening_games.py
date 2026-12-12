"""Play two frozen native opening policies against the historical roster on Sketch5."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot, audit as audit_starts
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_validation.contracts import command_for
from benchmarks.submission_composition.study import read, save


def audit(g, replay, clock, iso, metrics, table):
    assert not replay.get("failedSide") and not replay["warnings"] and replay["reason"]!="Move limit reached"
    replay_truth(replay,clock)
    startup = audit_startup(replay)
    frames = replay["frames"]
    side = "white" if g["white"] else "black"
    runs = [list(map(json.loads,path.read_text().splitlines())) for path in metrics]
    applied = Counter()
    transcript = hashlib.sha256(side.encode())
    for idx, (before, after) in enumerate(zip(frames,frames[1:])):
        own = (idx % 2 == 0) == g["white"]
        mover = idx % 2
        elapsed = before["clocks"][mover] + clock["increment"] - after["clocks"][mover]
        assert -.000002 <= elapsed < before["clocks"][mover]
        assert before["clocks"][1-mover] == after["clocks"][1-mover]
        if idx < 16:
            transcript.update(b"V"+before[side].encode())
        r = runs[int(not own)][idx//2]
        assert r["move"] == after["move"]
        if own:
            assert not str(r.get("error") or "").startswith("search integrity:")
            assert r["arenaLogging"]["droppedRecords"]==0
            if idx < 16 and g["model"]=="opening":
                n = r["privateOpening"]
                assert n["key"] == transcript.hexdigest()
                assert n["proposed"] == table.get(n["key"],{}).get("move")
                assert n["applied"] == (r["move"]!=n["original"])
                if n["applied"]:
                    assert n["proposed"] == r["move"] and not (r.get("kingGuard") or {}).get("changed")
                    applied["changes"] += 1
                    applied["beyondFirstTwoPlies"] += idx >= 2
            else:
                assert "privateOpening" not in r
            if idx < 16:
                transcript.update(b"M"+r["move"].encode()+b";")
    assert sum(map(len,runs)) == len(frames)-1
    freezes = [r for r in iso if r["operation"]=="freeze"]
    assert len(freezes)==2+len(frames)-1
    assert all(r["sampledRssBytes"]<8*1024**3 and all("T" in q["state"] or "Z" in q["state"] for q in r["processes"]) for r in freezes)
    return dict(startup=startup,plies=len(frames)-1,changes=applied["changes"],later=applied["beyondFirstTwoPlies"],
                nativeSources=dict(Counter(r["source"] for r in runs[0])),
                iterations=sum(r.get("iterations") or 0 for r in runs[0]))


def play(p, index):
    g = p["games"][index]
    out = ROOT/p["output"]
    folder = out/g["id"]/"game"
    folder.mkdir(exist_ok=False)
    py, payload = str(ROOT/p["nativePython"]), ROOT/p["payload"]
    actor_metrics, opponent_metrics = (folder/(n+".jsonl") for n in ("actor","opponent"))
    common = [py,"-I","-S","-B"]
    ordinary = common + [str(payload/"launch.py")]
    actor = ordinary if g["model"]=="native" else common + [str(ROOT/"benchmarks/plan_returns/opening_actor.py"),
             "--table",str(ROOT/p["table"]),"--payload",str(payload)]
    actor = actor + ["--seed",str(g["seed"]),"--metrics",str(actor_metrics)]
    opponent_seed = g["seed"] + 1000000
    if g["opponent"]=="release":
        opponent = ordinary+["--seed",str(opponent_seed),"--metrics",str(opponent_metrics)]
    else:
        roster=read(ROOT/p["rosterPlan"])
        spec=roster["bots"][g["opponent"]]
        checkout= ROOT/roster["opponentCheckout"] if spec["kind"]=="bounded-misty" else ROOT
        opponent=command_for(checkout,spec,read(ROOT/roster["manifest"]),opponent_seed,opponent_metrics)
    commands=[actor,opponent]; names=[g["model"],g["opponent"]]
    if not g["white"]:
        commands.reverse(); names.reverse()
    save(folder/"commands.json",commands)
    iso=[]
    bot=limited_bot(isolated_bot(referee.Bot,iso),out/"startup-slots",2,folder/"admission.jsonl",300)
    clock=p["clocks"][g["stage"]]
    try:
        with patch.object(referee,"Bot",bot):
            replay=referee.run_match(*commands,base=clock["base"],increment=clock["increment"],max_plies=clock["maxPlies"],
                                     match_id=g["id"],white_name=names[0],black_name=names[1])
    finally:
        save(folder/"isolation.json",iso)
    save(folder/"replay.json",replay)
    result=replay["result"]
    points=.5 if result=="1/2-1/2" else float((result=="1-0")==g["white"]) if result in ("1-0","0-1") else None
    save(folder/"score.json",dict(game=g,points=points,result=result,reason=replay["reason"],failedSide=replay.get("failedSide")))
    save(folder/"audit.json",audit(g,replay,clock,iso,(actor_metrics,opponent_metrics),read(ROOT/p["table"])))


def evaluate(p,out):
    groups=defaultdict(lambda:defaultdict(dict))
    for g in p["games"]:
        if g["stage"]=="screen":
            row=read(out/g["id"]/"game/score.json")
            assert row["game"]==g and not row["failedSide"]
            groups[g["opponent"]][g["model"]][g["pair"],g["white"]]=row["points"]
    report={};wins=0;passed=True
    for opp,arms in groups.items():
        points={name:sum(values.values()) for name,values in arms.items()}
        delta=[sum(arms["opening"][pair,c]-arms["native"][pair,c] for c in (True,False))/2 for pair in range(12)]
        rng=np.random.default_rng(p["seed"]+31)
        interval=np.quantile(np.array(delta)[rng.integers(12,size=(10000,12))].mean(1),[.025,.975])
        report[opp]=dict(points=points,denominator=24,paired95=interval.tolist())
        passed &= points["opening"]>=15 and points["opening"]>=points["native"]
        wins += points["opening"]>points["native"]
    return dict(scores=report,passed=bool(passed and wins>=2))


def study(p, path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as lock:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        hashes=pins(p);hashes.update(roster_pins(p));verify(hashes)
        save(out/"pins.json",hashes)
        hw=hardware(p); execution.LANES=hw["lanes"]
        save(out/"hardware.json",hw)
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch()
        def run(index,lane):
            dest=out/p["games"][index]["id"]
            r=execution.run_logged([ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(index)],
                   dest,lane,timeout=1800,slot_fd=lock)
            return dict(index=index,ok=r["returncode"]==0 and (dest/"game/audit.json").exists())
        def publish(row):
            with (out/"progress.jsonl").open("a") as stream:stream.write(json.dumps(row)+"\n")
        try:
            for stage in ("safety","screen"):
                ids=[i for i,g in enumerate(p["games"]) if g["stage"]==stage]
                receipts=schedule(ids,hw["lanes"][:min(len(ids),len(hw["lanes"]))],run,publish)
                assert len(receipts)==len(ids) and all(r["ok"] for r in receipts), "Inspect every failed game receipt"
                if stage=="safety":
                    changes=sum(read(out/p["games"][i]["id"]/"game/audit.json")["changes"] for i in ids)
                    save(out/"safety.json",dict(completed=len(ids),changes=changes,passed=changes>0))
                    if not changes:return
            start=audit_starts(sorted(out.glob("*/game/admission.jsonl")),2)
            assert start["initializations"]==2*len(p["games"])
            save(out/"startup-audit.json",start)
            save(out/"review.json",evaluate(p,out))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise
        finally:
            verify(hashes)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:study(plan,args.plan.resolve())
    else:play(plan,args.game)
