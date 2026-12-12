"""Measure leaf scaling in the real Linux player, then play gated fresh games."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import random
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search import startup_admission
from benchmarks.continuation_value import worker_v3
from benchmarks.correction_returns.study import execution, hardware, pins, verify
from benchmarks.full_belief.twin_remainder import one_start
from benchmarks.leaf_learning.scale_package import build, CONTROL, LABEL, PARENT
from benchmarks.live_belief.study import verify_retained
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.plan_returns.opening_games import audit as audit_game
from benchmarks.submission_composition.study import read, save, sha, unpack

ARMS = ("release-fixed", "control-fixed", "scale-fixed", "release-time-a", "release-time-b", "scale-time")


def activation(row, scale):
    assert row.get("leafScale") == dict(stockfish=scale, material=scale, kingAware=True, kingBand=1.0), row.get("leafScale")
    assert len(row["roots"]) <= 32


def valid_row(row):
    if row.get("error"):
        verify_retained(row, dict(move=row["move"], ply=row["ply"]+1))
    assert row["decisionSeconds"] <= row["budgetSeconds"] + .05
    assert row["uci"]["restarts"] == row["uci"]["hardKills"] == 0


def case_study(p, i, root):
    private = read(ROOT / p["cases"][i])
    ply = len(private["observations"]) - 1
    seed = p["decisionSeed"] + i
    order = list(ARMS)
    random.Random(seed).shuffle(order)
    baseline = None
    records = {}
    for arm in order:
        control = arm.startswith("control")
        candidate = not arm.startswith("release")
        package = root/"package" if candidate else ROOT/p["payload"]
        params = dict(python=p["nativePython"], payload=str(package))
        target = root/f"case-{i:02d}"/arm
        with patch.dict(os.environ, {CONTROL: "1" if control else "0"}), patch.object(worker_v3,"startup_slot",one_start):
            actor = worker_v3.Actor(params, private["side"], seed, target, root/"slots")
            try:
                init = actor.call(dict(op="restore", seconds=120, observations=private["observations"],
                                       ownMoves=private["ownMoves"]), 125)
                identity = [init[k] for k in ("transcriptSha256","digest","worlds","legal","endpoint","observation")]
                baseline = identity if baseline is None else baseline
                assert identity == baseline and init["endpoint"] == init["ply"] == ply
                assert init["complete"] and init["observation"] == private["observations"][-1]
                fixed = 16 if arm.endswith("fixed") else None
                result = actor.call(dict(op="play", clock=private["clock"], increment=2., iterations=fixed), 20.)
                row = result["row"]
                assert row["move"] == result["move"] and row["move"] in init["legal"]
                assert row["digest"] == init["digest"] and row["endpoint"] == ply
                valid_row(row)
                assert result["seconds"] <= row["budgetSeconds"] + .35
                assert read(target/"metrics.launch.json")["candidate"] == (LABEL if candidate else PARENT)
                if candidate:
                    activation(row, 500 if control else 1000)
                records[arm] = dict(move=row["move"], roots=row["roots"], source=row["source"], error=row["error"],
                    worlds=row["currentWorlds"], iterations=row["iterations"], nodes=row["treeNodes"],
                    policyAction=row.get("policyAction"), guardChanged=(row.get("kingGuard") or {}).get("changed"),
                    values=(row.get("kingGuard") or {}).get("values",{}), seconds=row["decisionSeconds"],
                    fixed=result["fixedSearch"], budget=row["budgetSeconds"])
            finally:
                actor.close()
            assert read(target/"exit.json")["returncode"] == 0
    save(root/f"case-{i:02d}"/"result.json",dict(ply=ply,side=private["side"],order=order,arms=records))


def evaluate_panel(p, root):
    counts = Counter()
    costs = []
    for i in range(len(p["cases"])):
        rows = read(root/f"case-{i:02d}"/"result.json")["arms"]
        a,b,c,t,u,v = (rows[k] for k in ARMS)
        counts["internalDeadlines"] += sum(bool(r["error"]) for r in rows.values())
        counts["timedChanges"] += t["move"] != v["move"]
        counts["identicalTimedRerunChanges"] += t["move"] != u["move"]
        counts["exhaustedCases"] += a["worlds"] == 0
        assert all(r["roots"] == a["roots"] for r in (b,c)), "Different fixed-work world draw"
        if not all(r["fixed"] and r["iterations"]==16 and r["error"] is None for r in (a,b,c)):
            counts["unmatchedWork"] += 1
            continue
        parity = all(a[k] == b[k] for k in ("move","source","fixed","values","policyAction"))
        counts["defaultOffMismatches"] += not parity
        counts["matched"] += 1
        counts["fixedMoveChanges"] += a["move"] != c["move"]
        counts["changedValues"] += abs(a["fixed"]["value"]-c["fixed"]["value"])>1e-6
        costs.append(c["seconds"] / a["seconds"])
    cost = median(costs) if costs else None
    starts = startup_admission.audit(sorted(root.glob("case-*/*/startup.jsonl")),1)
    assert starts["initializations"] == len(p["cases"])*len(ARMS)
    passed = counts["matched"]>=20 and not counts["defaultOffMismatches"] and counts["fixedMoveChanges"]>=1 and counts["changedValues"]>=1 and cost<=1.25
    return dict(counts=dict(counts),medianFixedCostRatio=cost,passed=bool(passed),startups=starts["initializations"])


def game(p, i, root):
    import referee
    g = p["games"][i]
    folder = root/g["id"]
    commands = []
    metrics = [folder/"actor.jsonl",folder/"opponent.jsonl"]
    for package,seed,log in zip((root/"package",ROOT/p["payload"]),(g["seed"],g["seed"]+1000000),metrics):
        commands.append([str(ROOT/p["nativePython"]),"-I","-S","-B",str(package/"launch.py"),"--seed",str(seed),"--metrics",str(log)])
    names = [LABEL,PARENT]
    if not g["white"]:
        commands.reverse()
        names.reverse()
    clock = p["clocks"][g["stage"]]
    iso = []
    bot = startup_admission.limited_bot(isolated_bot(referee.Bot,iso),root/"slots",1,folder/"admission.jsonl",300)
    save(folder/"commands.json",commands)
    try:
        with patch.object(referee,"Bot",bot):
            replay = referee.run_match(*commands,base=clock["base"],increment=clock["increment"],max_plies=clock["maxPlies"],
                                       match_id=g["id"],white_name=names[0],black_name=names[1])
    finally:
        save(folder/"isolation.json",iso)
    save(folder/"replay.json",replay)
    outcome = replay["result"]
    points = .5 if outcome=="1/2-1/2" else float((outcome=="1-0")==g["white"]) if outcome in ("1-0","0-1") else None
    save(folder/"score.json",dict(game=g,result=outcome,reason=replay["reason"],points=points,failure=replay.get("failedSide")))
    report = audit_game(dict(g,model="native"),replay,clock,iso,metrics,{})
    for log,label in zip(metrics,(LABEL,PARENT)):
        assert read(log.with_suffix(".launch.json"))["candidate"] == label
        for line in log.read_text().splitlines():
            row=json.loads(line)
            valid_row(row)
            if label==LABEL:
                activation(row,1000)
    save(folder/"audit.json",report)


def run(p,path,root):
    with compute_slot(p["id"]) as lock:
        root.mkdir(exist_ok=False)
        save(root/"protocol.json",p)
        try:
            frozen = pins(p)
            verify(frozen)
            archive = root/"fogitos-leaf-scale-1000-rc1.zip"
            build(ROOT/p["archive"], archive)
            unpack(archive, root/"package", sha(archive))
            save(root/"build.json",dict(parent=sha(ROOT/p["archive"]),candidate=sha(archive)))
            frozen.update({str((root/"package"/k).relative_to(ROOT)):v["sha256"] for k,v in read(root/"package/package-manifest.json")["files"].items()})
            hw = hardware(p)
            lanes = execution.LANES = hw["lanes"]
            save(root/"hardware.json",hw)
            (root/"slots").mkdir()
            (root/"slots/0").touch(exist_ok=False)
            check = [ROOT/p["nativePython"],"-I","-S","-B",Path(__file__).with_name("scale_contract.py"),root/"package"]
            contract = execution.run_logged(check, root/"contract",0,timeout=45,slot_fd=lock)
            assert contract["returncode"] == 0, "leaf contract"
            def batch(indices, mode):
                def once(i,lane):
                    folder=root/(f"case-{i:02d}" if mode=="case" else p["games"][i]["id"])
                    folder.mkdir(exist_ok=False)
                    cmd=[ROOT/p["python"],"-B",Path(__file__).resolve(),path,"--"+mode,str(i)]
                    proc=execution.run_logged(cmd,folder/"execution",lane,timeout=1200 if mode=="case" else p["maxGameSeconds"],slot_fd=lock)
                    return dict(index=i,mode=mode,ok=proc["returncode"]==0)
                def record(row):
                    with (root/"progress.jsonl").open("a") as handle:
                        handle.write(json.dumps(row)+"\n")
                    print(row,flush=True)
                completed=schedule(indices,lanes[:len(indices)],once,record)
                assert len(completed)==len(indices) and all(row["ok"] for row in completed), mode
            batch(list(range(len(p["cases"]))),"case")
            panel = evaluate_panel(p,root)
            save(root/"panel.json",panel)
            verify(frozen)
            if not panel["passed"]:
                save(root/"review.json",dict(status="diagnostic gate failed",games=0,panel=panel))
                return
            scores={}
            for stage in ("safety","screen"):
                indices=[i for i,g in enumerate(p["games"]) if g["stage"]==stage]
                batch(indices,"game")
                results=[read(root/p["games"][i]["id"]/"score.json") for i in indices]
                starts=startup_admission.audit([root/p["games"][i]["id"]/"admission.jsonl" for i in indices],1)
                assert starts["initializations"]==len(indices)*2
                scores[stage]=dict(games=len(results),points=sum(x["points"] for x in results),
                                   WDL=dict(Counter(str(x["points"]) for x in results)))
                save(root/(stage+".json"),scores[stage])
            verify(frozen)
            save(root/"review.json",dict(status="complete",scores=scores,eligible=scores["screen"]["points"]>=15))
        except BaseException as exc:
            save(root/"failure.json",dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--case",type=int)
    group.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    output=ROOT/plan["output"]
    if args.case is not None:
        case_study(plan,args.case,output)
    elif args.game is not None:
        game(plan,args.game,output)
    else:
        run(plan,args.plan.resolve(),output)
