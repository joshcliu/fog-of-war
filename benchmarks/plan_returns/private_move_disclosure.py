"""Seal private move mixtures, then compare them with paired terminal returns."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
import numpy as np
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.native_ensemble_replication import first_reply
from benchmarks.submission_composition.study import read, save, sha
from reference.evaluator import Stockfish
from research.observation_planner import compatible_boards
from research.private_move_disclosure import check_solver, choose

PLAN = ROOT / "benchmarks/plans/private-move-disclosure-2026-11-16-v1.json"
ENGINE = ROOT / "reference/assets/stockfish14"
ROOT_INDEX = ROOT / "benchmarks/plans/local-native-planner-agreement-2026-11-16-v1.json"


def inputs(protocol):
    jobs = []
    index = read(ROOT_INDEX)
    for name, cohort in protocol["panels"].items():
        p = read(ROOT / "benchmarks/plans" / (cohort + ".json"))
        origins = ROOT / p["discovery"]
        if name == "prospective":
            selected = read(origins / "selection.json")
        else:
            specs = read(ROOT / index["historical" if name == "historical" else "fresh"][0])
            traces = {r["spec"]["id"]:r["spec"] for r in specs if r["status"] == "complete"}
        for c in p["cases"].values():
            if name == "prospective" and c["index"] in protocol["prospectiveExclusions"]:
                continue
            priv = read(origins / c["id"] / (c["side"] + "-private.json"))
            white = c["side"] == "white"
            tracker = ObservationTracker(white)
            assert len(priv["observations"]) == c["ply"] + 1
            for ply, view in enumerate(priv["observations"]):
                tracker.observe(view)
                if str(ply) in priv["ownMoves"]:
                    assert ply < c["ply"] and (ply % 2 == 0) == white
                    tracker.record_move(chess.Move.from_uci(priv["ownMoves"][str(ply)]))
            menu = tuple(sorted(m.uci() for m in tracker.legal_moves()))
            if name == "prospective":
                origin = selected[c["index"]]
                assert origin["opening"] == c["opening"] and origin["actions"] == c["actions"]
                folder = ROOT / "results" / origin["study"]
                src = read(folder / "protocol.json")
                pair = [first_reply(folder, src["cases"][str(origin["parent"])], src["jobs"][j]) for j in origin["jobs"]]
                assert all(x["view"] == tracker.current and set(x["legal"]) == set(menu) for x in pair)
                assert [x["move"] for x in pair] == c["actions"]
                fens = set(pair[0]["roots"]) | set(pair[1]["roots"])
                native = c["actions"][0]
            else:
                trace = ROOT / traces[c["id"]]["directory"] / "opponent.jsonl"
                with trace.open() as stream:
                    row, = [v for line in stream if (v := json.loads(line))["ply"] == c["ply"]]
                native = c["policy"]["native"]
                assert row["move"] == native and row["source"] == "search"
                fens = row["roots"]
            actions = [native, *sorted(set(c["actions"]) - {native})]
            assert set(actions) <= set(menu)
            jobs.append((name,c["index"],cohort+"/"+c["id"],white,tracker.current,menu,sorted(set(fens)),actions))
    return jobs


def run_case(job):
    panel, index, key, white, view, menu, fens, actions = job
    worlds, removed = compatible_boards(fens, view, white, menu)
    engine = Stockfish(ENGINE)
    # Start every uncached analysis with an independent UCI game identity.
    analyse = engine.engine.analyse
    engine.engine.analyse = lambda b, *args, **kw: analyse(b, *args, game=object(), **kw)
    try:
        result = choose(worlds, actions, key, engine)
        return dict(panel=panel,index=index,id=key,native=actions[0],excluded=removed,
                    stockfishCalls=engine.calls,castlingDirectCalls=engine.castle_fallbacks,**result)
    finally:
        engine.close()


def prepare(protocol, out):
    check_solver()
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", protocol)
    jobs = inputs(protocol)
    assert len(jobs) == 37 + 39 + 25
    with ProcessPoolExecutor(max_workers=4) as pool:
        choices = list(pool.map(run_case,jobs))
    save(out / "choices.json", choices)
    checks = {}
    for panel in protocol["panels"]:
        rows = [r for r in choices if r["panel"] == panel]
        checks[panel] = dict(origins=len(rows), worlds=sum(r["worlds"] for r in rows),
            evaluatedReplies=sum(r["replies"] for r in rows), conflicts=sum(r["conflicting"] for r in rows),
            ambiguousSignals=sum(r["ambiguous"] for r in rows), withConflict=sum(r["conflicting"] > 0 for r in rows),
            mixed=sum(substantial(r) for r in rows), meanModelGain=float(np.mean([r["gain"] for r in rows])))
    save(out / "sealed.json", dict(panels=checks, choices=sha(out/"choices.json"), protocol=sha(PLAN),
        engine=sha(ENGINE), code={p.name:sha(p) for p in (Path(__file__), ROOT/"research/private_move_disclosure.py")}))
    print(json.dumps(checks), flush=True)


def substantial(row):
    probabilities = sorted(row["policy"].values(), reverse=True)
    return len(probabilities)>1 and probabilities[1] >= .05 and row["gain"] > 1e-5


def evaluate(protocol, out):
    sealed = read(out / "sealed.json")
    assert sha(out/"choices.json") == sealed["choices"] and sha(PLAN) == sealed["protocol"]
    choices = read(out / "choices.json")
    panels = {}
    examples = []
    for panel, cohort in protocol["panels"].items():
        folder = ROOT / "results" / cohort
        p = read(folder / "protocol.json")
        assert p == read(ROOT / "benchmarks/plans" / (cohort+".json"))
        summary = read(folder/"review.json")
        if panel == "prospective":
            assert summary["games"] == 216 and read(ROOT/"results/remote-jobs"/cohort/"state.json")["exitCode"]==0
        else:
            assert read(folder / "wire-review.json")["cleanExits"] == 2*len(p["jobs"])
        returns = defaultdict(dict)
        for j in p["jobs"]:
            c = p["cases"][str(j["parent"])]
            s = read(folder / f"branch-{j['index']:04d}" / "result.json")
            assert s["job"] == j and s["status"] == "complete"
            points = {"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[s["result"]]
            data = returns[c["index"], j["opponent"], c["actions"][j["action"]]]
            assert j["repeat"] not in data
            data[j["repeat"]] = points
        totals = {}
        origin_differences = []
        rows = [r for r in choices if r["panel"] == panel]
        for defender in p["opponents"]:
            diffs = []
            pts = np.zeros(3)
            for r in rows:
                labels = {a:sum(returns[r["index"],defender,a].values()) for a in r["policy"]}
                assert all(len(returns[r["index"],defender,a])==p["repeats"] for a in labels)
                mixed = sum(r["policy"][a]*v for a,v in labels.items())
                pts += [labels[r["native"]],labels[r["announced"]],mixed]
                diffs.append((mixed-labels[r["native"]])/p["repeats"])
                if substantial(r):
                    examples.append(dict(id=r["id"],panel=panel,defender=defender,points=labels,policy=r["policy"],massGain=r["gain"]))
            totals[defender] = dict(native=pts[0],announced=pts[1],hiddenMixed=pts[2],outOf=len(rows)*p["repeats"])
            origin_differences.append(diffs)
        panels[panel] = dict(points=totals)
        if panel == "prospective":
            assert len({p["cases"][str(r["index"])]["opening"] for r in rows}) == len(rows) == 25
            deltas = np.mean(origin_differences,axis=0)
            rng = np.random.default_rng(216116001)
            interval=np.quantile(deltas[rng.integers(25,size=(20000,25))].mean(axis=1),[.025,.975])
            panels[panel].update(paired95=interval.tolist(), passed=bool(interval[0]>0 and
                sealed["panels"][panel]["mixed"]>=8 and all(t["hiddenMixed"]>max(t["announced"],t["native"]) for t in totals.values())))
    save(out/"examples.json",examples)
    save(out/"review.json",dict(panels=panels,choices=sealed["choices"]))
    print(json.dumps(panels), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["prepare","evaluate"])
    args = parser.parse_args()
    protocol = read(PLAN)
    with compute_slot("private action disclosure " + args.stage):
        (prepare if args.stage == "prepare" else evaluate)(protocol,ROOT/protocol["output"])
