"""Balanced whole games testing the interaction between on-policy distillation and native planning."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]

import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot,audit as audit_starts
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_validation.contracts import command_for
from benchmarks.plan_returns.world_search_games import audit
from benchmarks.submission_composition.study import read, save, sha


def game(plan, index):
    g = plan["games"][index]
    output = ROOT/plan["output"]
    folder = output/g["id"]/"game"
    folder.mkdir()
    native = [str(ROOT/plan["nativePython"]),"-I","-S","-B"]
    payload = str(ROOT/plan["payload"])
    learner = str(ROOT/plan["python"])
    release = [*native, str(Path(payload)/"launch.py")]
    weights = ROOT/plan["models"][g["generation"]]
    if g["model"]=="world-search":
        player = [*native,str(ROOT/"benchmarks/plan_returns/world_search_actor.py"),
                  "--model",str(weights),"--learner-python",learner,"--payload",payload,"--seed",str(g["seed"])]
    elif g["model"]=="learner":
        player = [learner,"-B",str(ROOT/"benchmarks/plan_returns/apprentice_actor.py"),"--model",str(weights)]
    else:
        assert g["model"]=="release"
        player = [*release,"--seed",str(g["seed"])]
    player += ["--metrics",str(folder/"actor.jsonl")]
    seed = g["seed"]+1000000
    if g["opponent"]=="release":
        defender = [*release,"--seed",str(seed),"--metrics",str(folder/"opponent.jsonl")]
    else:
        roster = read(ROOT/plan["rosterPlan"])
        spec = roster["bots"][g["opponent"]]
        assert spec["kind"]=="native-auxiliary"
        defender = command_for(ROOT,spec,read(ROOT/roster["manifest"]),seed,folder/"opponent.jsonl")
    commands, names = [player,defender],[g["arm"],g["opponent"]]
    if not g["white"]:
        commands.reverse()
        names.reverse()
    save(folder/"commands.json",commands)
    isolation = []
    bot = limited_bot(isolated_bot(referee.Bot,isolation),output/"startup-slots",2,folder/"admission.jsonl",300.)
    try:
        with patch.object(referee,"Bot",bot):
            replay = referee.run_match(*commands,base=180.,increment=2.,max_plies=1536,match_id=g["id"],
                                       white_name=names[0],black_name=names[1])
    finally:
        save(folder/"isolation.json",isolation)
    save(folder/"replay.json",replay)
    points = {"1-0":float(g["white"]),"0-1":float(not g["white"]),"1/2-1/2":.5}.get(replay["result"])
    save(folder/"score.json",dict(game=g,points=points,reason=replay["reason"],failedSide=replay.get("failedSide")))
    save(folder/"audit.json",audit(g,replay,folder,isolation,weights))


def summarize(plan,output):
    table = defaultdict(lambda:defaultdict(dict))
    reasons = Counter()
    for g in plan["games"]:
        folder = output/g["id"]/"game"
        s = read(folder/"score.json")
        assert s["game"]==g and not s["failedSide"] and (folder/"audit.json").exists()
        cell = table[g["opponent"]][g["arm"]]
        key = (g["pair"],g["white"])
        assert key not in cell
        cell[key] = s["points"]
        reasons[s["reason"]] += 1
    rng = np.random.default_rng(plan["seedBase"]+90)
    draws = rng.integers(12,size=(10000,12))
    scores = {}
    eligible = True
    for opponent,arms in table.items():
        assert len(arms)==5 and all(len(scores)==24 for scores in arms.values())
        totals = {name:sum(cell.values()) for name,cell in arms.items()}
        arrays = {name:np.array([sum(cell[i,c] for c in (True,False))/2 for i in range(12)]) for name,cell in arms.items()}
        effects = {"newWeightsAlone":arrays["mixed-alone"] - arrays["old-alone"],
                   "newWeightsWithSearch":arrays["mixed-search"] - arrays["old-search"],
                   "mixedSearchVsNative":arrays["mixed-search"] - arrays["native"]}
        effects["interaction"] = effects["newWeightsWithSearch"] - effects["newWeightsAlone"]
        scores[opponent] = dict(points=totals,pairedEffects={k:dict(mean=float(v.mean()),
            interval95=np.quantile(v[draws].mean(1),[.025,.975]).tolist()) for k,v in effects.items()})
        eligible &= totals["mixed-search"]>=15 and totals["mixed-search"]>max(totals["native"],totals["old-search"])
    return dict(games=len(plan["games"]),reasons=reasons,scores=scores,forfeits=0,eligibleForConfirmation=eligible)


def study(plan,path):
    output = ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        output.mkdir(exist_ok=False)
        save(output/"protocol.json",plan)
        expected = {**pins(plan),**roster_pins(plan)}
        verify(expected)
        save(output/"pins.json",expected)
        hw = hardware(plan)
        execution.LANES = hw["lanes"]
        save(output/"hardware.json",hw)
        slots = output/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()

        def run(i,lane):
            folder = output/plan["games"][i]["id"]
            cmd = [ROOT/plan["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(i)]
            receipt = execution.run_logged(cmd,folder,lane,timeout=1800,slot_fd=lock)
            return dict(index=i,ok=receipt["returncode"]==0 and (folder/"game/audit.json").is_file())

        def record(row):
            with (output/"progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row)+"\n")

        try:
            for indices in (list(range(4)),list(range(4,len(plan["games"])))):
                done = schedule(indices,hw["lanes"][:len(indices)],run,record)
                assert len(done)==len(indices) and all(r["ok"] for r in done), "Inspect failed game or audit"
                if indices[0]==0:
                    matches = [plan["games"][i] for i in indices]
                    for g in matches:
                        audit_record = read(output/g["id"]/"game/audit.json")
                        if g["model"]=="world-search":
                            assert audit_record["modes"].get("world-search",0)>0
                    save(output/"pilots.json",done)
            stats = summarize(plan,output)
            startup = audit_starts(sorted(output.glob("*/game/admission.jsonl")),2)
            assert startup["initializations"]==2*len(plan["games"])
            verify(expected)
            save(output/"review.json",stats)
        except BaseException as exc:
            save(output/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    ap.add_argument("--game",type=int)
    args=ap.parse_args()
    p=read(args.plan)
    if args.game is None:
        study(p,args.plan.resolve())
    else:
        game(p,args.game)
