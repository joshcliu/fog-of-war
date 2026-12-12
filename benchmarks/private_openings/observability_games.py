"""Matched scratch games for an exact information-seeking opening and two controls."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot, audit as audit_starts
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.plan_returns import opening_games
from benchmarks.submission_composition.study import read, save, sha
from research.private_opening import OpeningHistory


def serial_start(parent, directory, original, log, timeout):
    assert original == 2
    return limited_bot(parent, directory, 1, log, timeout)


def inspect_game(folder, spec, tables):
    replay = read(folder/"replay.json")
    frames = replay["frames"]
    actor = [json.loads(line) for line in (folder/"actor.jsonl").read_text().splitlines()]
    opponent = [json.loads(line) for line in (folder/"opponent.jsonl").read_text().splitlines()]
    side = "white" if spec["white"] else "black"
    hist = OpeningHistory(spec["white"])
    notes, errors, sizes = [], [], []
    for ply,(previous,current) in enumerate(zip(frames,frames[1:])):
        hist.observe(previous[side])
        mine = (ply%2==0)==spec["white"]
        row=(actor if mine else opponent)[ply//2]
        if row.get("error"):
            errors.append(dict(ply=ply,actor=mine,source=row.get("source"),error=row["error"]))
        move=current["move"]
        assert row["move"]==move
        if not mine:continue
        if ply in (4,5,8,9,12,13):
            sizes.append(dict(ply=ply,boards=row["currentWorlds"],source=row["source"]))
        if ply<16:
            key=hist.key()
            note=row.get("privateOpening")
            proposals={name:t.get(key,{}).get("move") for name,t in tables.items()}
            if spec["arm"]=="native":
                assert note is None
                original=move
            else:
                assert note["key"]==key and note["proposed"]==proposals[spec["arm"]]
                assert note["applied"]==(move!=note["original"])
                if note["applied"]:
                    assert ply<4 and move==note["proposed"]
                original=note["original"]
            if ply<4:notes.append(dict(ply=ply,key=key,proposals=proposals,move=move,original=original))
            hist.own_move(move)
    return dict(plies=len(frames)-1, notes=notes, errors=errors, subsequentBelief=sizes,
                source=dict(Counter(row["source"] for row in actor)), opponentSource=dict(Counter(row["source"] for row in opponent)),
                decisionSeconds=sum(float(row["decisionSeconds"]) for row in actor),
                payloadTurns=len(actor),replay=sha(folder/"replay.json"),trace=sha(folder/"actor.jsonl"),
                opponentTrace=sha(folder/"opponent.jsonl"))


def play(plan,index):
    game=plan["games"][index]
    tables={k:read(ROOT/name) for k,name in plan["tables"].items()}
    table=plan["tables"][game["arm"] if game["arm"]!="native" else "reference"]
    with patch.object(opening_games,"limited_bot",serial_start):
        opening_games.play(dict(plan,table=table),index)
    folder=ROOT/plan["output"]/game["id"]/"game"
    save(folder/"opening-audit.json",inspect_game(folder,game,tables))


def summarize(plan,stage):
    groups=defaultdict(lambda:defaultdict(dict))
    changes, sources, errors=Counter(),Counter(),[]
    for g in plan["games"]:
        if g["stage"]!=stage:continue
        folder=ROOT/plan["output"]/g["id"]/"game"
        row=read(folder/"score.json"); a=read(folder/"opening-audit.json")
        assert row["game"]==g and row["points"] in (0,.5,1) and not row["failedSide"]
        cell=groups[g["opponent"]][g["arm"]]
        key=(g["pair"],g["white"])
        assert key not in cell
        cell[key]=row["points"]
        sources.update(a["source"])
        for n in a["notes"]:
            if g["arm"]=="information" and n["proposals"]["information"]!=n["proposals"]["reference"]:
                changes["eligibleInformationDecisions"]+=1
                changes["informationMovePlayed"]+=int(n["move"]==n["proposals"]["information"])
        errors.extend(dict(game=g["id"],**e) for e in a["errors"])
    totals={op:{arm:sum(cell.values()) for arm,cell in arms.items()} for op,arms in groups.items()}
    result=dict(scores=totals,changes=changes,sources=sources,internalErrors=errors)
    if stage=="screen":
        rng=np.random.default_rng(plan["seed"]+33); interval={}
        for op,arms in groups.items():
            assert all(len(c)==24 for c in arms.values())
            interval[op]={}
            for comp in ("native","reference"):
                delta=np.array([sum(arms["information"][i,c]-arms[comp][i,c] for c in (True,False))/2
                                for i in range(12)])
                interval[op][comp]=np.quantile(delta[rng.integers(12,size=(20000,12))].mean(axis=1),[.025,.975]).tolist()
        passed=all(t["information"]>=15 and min(t["information"]-t[m] for m in ("native","reference"))>=0
                   for t in totals.values()) and all(sum(t["information"]-t[m] for t in totals.values())>0
                   for m in ("native","reference"))
        result.update(paired95=interval,pointsGate=passed,eligibleForConfirmation=passed and not errors
                      and changes["informationMovePlayed"]>0)
    return result


def run(plan,path):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        h={**pins(plan),**roster_pins(plan)};verify(h)
        out.mkdir(exist_ok=False);save(out/"protocol.json",plan);save(out/"pins.json",h)
        hw=hardware(plan);execution.LANES=hw["lanes"];save(out/"hardware.json",hw)
        assert len(hw["lanes"])<=plan["resources"]["maximumWorkers"]
        slots=out/"startup-slots";slots.mkdir();(slots/"0").touch(exist_ok=False)
        def launch(i,lane):
            dest=out/plan["games"][i]["id"]
            row=execution.run_logged([ROOT/plan["python"],"-B",Path(__file__).resolve(),path,"--game",str(i)],
                                     dest,lane,timeout=1800,slot_fd=lock)
            return dict(index=i,ok=row["returncode"]==0 and (dest/"game/opening-audit.json").is_file())
        def publish(r):
            with (out/"progress.jsonl").open("a") as stream:stream.write(json.dumps(r)+"\n")
        try:
            for stage in ("safety","screen"):
                ids=[i for i,g in enumerate(plan["games"]) if g["stage"]==stage]
                receipts=schedule(ids,hw["lanes"][:len(ids)],launch,publish)
                assert len(receipts)==len(ids) and all(r["ok"] for r in receipts), "Inspect all failed games"
                starts=audit_starts(sorted(out.glob("*/game/admission.jsonl")),1)
                assert not any(r["error"] for r in starts["intervals"])
                assert starts["initializations"]==2*sum(g["stage"]==stage or stage=="screen" for g in plan["games"])
                summary=summarize(plan,stage);save(out/(stage+".json"),summary)
                if stage=="safety" and any(e for e in summary["internalErrors"]
                                          if "deadline" not in str(e["error"]).lower()):
                    raise RuntimeError("safety actor error")
            save(out/"review.json",dict(**summary,starts=starts["initializations"],peakStartup=starts["maximumConcurrentStartup"]))
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e))); raise
        finally:verify(h)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("plan",type=Path);p.add_argument("--game",type=int)
    args=p.parse_args();path=args.plan.resolve();plan=read(path)
    if args.game is None:run(plan,path)
    else:play(plan,args.game)
