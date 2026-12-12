"""Query frozen search on decisions reached by a private student, and audit its wire inputs."""
from collections import Counter
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns.study import execution, hardware, pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save, sha
from uniform_random import ObservationTracker
import chess


def query(plan, record, dest, seed):
    path = ROOT/plan["origins"]/record["teacherInput"]
    assert sha(path) == record["privateInputSha256"]
    private = read(path)
    assert set(private) == {"side", "clock", "observations", "ownMoves"}
    tracker = ObservationTracker(private["side"] == "white")
    for ply, observation in enumerate(private["observations"]):
        tracker.observe(observation)
        if str(ply) in private["ownMoves"]:
            move = chess.Move.from_uci(private["ownMoves"][str(ply)])
            assert move in tracker.legal_moves()
            tracker.record_move(move)
    menu = sorted(m.uci() for m in tracker.legal_moves())
    assert record["studentMove"] in menu
    history = {k:private[k] for k in ("observations","ownMoves")}
    slots = ROOT / plan["output"] / "startup-slots"
    actor = Actor(dict(python=plan["nativePython"],payload=plan["payload"]), private["side"], seed, dest, slots)
    move, source = None, None
    req = dict(op="restore", seconds=120., **history)
    clock = private["clock"]
    try:
        state = actor.call(req,125.)
        assert state["transcriptSha256"] == digest(history)
        assert state["observation"] == history["observations"][-1] and state["legal"] == menu
        assert state["ply"] == record["ply"]
        usable = bool(state["complete"] and state["endpoint"] == record["ply"] and state["worlds"] > 0)
        if usable:
            result = actor.call(dict(op="play",clock=clock,increment=2.,iterations=None),min(9.,clock+.35))
            row = result["row"]
            move, source = result["move"],row["source"]
            assert result["legal"] == menu and result["observation"] == state["observation"]
            assert move == row["move"] and move in menu and result["ply"] == record["ply"]
            assert result["seconds"] < clock and result["seconds"] <= row["budgetSeconds"] + .35
            assert not str(row.get("error") or "").startswith("search integrity:")
    finally:
        actor.close()
    assert read(dest/"exit.json") == {"returncode":0}
    seen = [json.loads(line)["value"] for line in (dest/"private-rpc.jsonl").read_text().splitlines()
            if json.loads(line)["direction"]=="input"]
    expected = [dict(side=private["side"]),req]
    if usable:
        expected.append(dict(op="play",clock=clock,increment=2.,iterations=None))
    assert seen == expected + [dict(op="close")]
    return dict(seed=seed,move=move,source=source,worlds=state["worlds"],usable=usable)


def run_case(plan, index):
    record = plan["cases"][index]
    dest = ROOT/plan["output"]/f"case-{index:03d}"
    answers = [query(plan,record,dest/f"repeat-{rep}",plan["querySeed"]+2*index+rep) for rep in range(2)]
    paired = all(r["usable"] for r in answers)
    reliable = (paired and all(r["source"] in ("search","book") for r in answers)
                and answers[0]["move"] == answers[1]["move"])
    save(dest/"answers.json",dict(inputSha256=record["privateInputSha256"],answers=answers,paired=paired,
         correction=bool(reliable and answers[0]["move"]!=record["studentMove"])))


def study(plan, plan_path):
    dest = ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        dest.mkdir(exist_ok=False)
        save(dest/"protocol.json",plan)
        files = pins(plan)
        verify(files)
        save(dest/"pins.json",files)
        resources = hardware(plan)
        execution.LANES = resources["lanes"]
        save(dest/"hardware.json",resources)
        slots = dest/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        def run(index,lane):
            directory = dest/f"case-{index:03d}"
            r = execution.run_logged([ROOT/plan["python"],"-B",Path(__file__).resolve(),plan_path,"--case",str(index)],
                directory,lane,timeout=370,slot_fd=lock)
            return dict(index=index,ok=r["returncode"]==0 and (directory/"answers.json").is_file())
        def publish(row):
            with (dest/"progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row)+"\n")
        receipts = schedule(list(range(len(plan["cases"]))),resources["lanes"],run,publish)
        assert len(receipts) == len(plan["cases"]) and all(r["ok"] for r in receipts)
        counts = Counter()
        colors,opponents=set(),set()
        for i,c in enumerate(plan["cases"]):
            r=read(dest/f"case-{i:03d}/answers.json")
            assert r["inputSha256"] == c["privateInputSha256"]
            counts["pairedRestored"] += r["paired"]
            counts["twoSeedCorrection"] += r["correction"]
            if r["correction"]:
                colors.add(c["side"])
                opponents.add(c["opponent"])
        passed = (counts["pairedRestored"]>=20 and counts["twoSeedCorrection"]>=12 and
                  len(colors)==2 and opponents==set(plan["collectionOpponents"]))
        save(dest/"review.json",dict(cases=len(receipts),queries=2*len(receipts),counts=counts,
             colors=sorted(colors),opponents=sorted(opponents),eligibleForPairedContinuations=passed))
        verify(files)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    parser.add_argument("--case",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.case is None:
        study(plan,args.plan.resolve())
    else:
        run_case(plan,args.case)
