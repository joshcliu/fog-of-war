"""Use the live residual clock to compare a 32-board plan with its 128-board check."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
from statistics import median
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read, save, sha


def digest(text):
    return sha256(text.encode()).hexdigest()


def score_game(model, folder, spec, bans):
    from referee import FowBoard, observation
    from benchmarks.strategic_options.policy import safe_menu

    reasons = Counter()
    rows = []
    frames = read(folder/"replay.json")["frames"]
    side = spec["color"]
    opening = " ".join(f["move"] for f in frames[1:9])
    longer = " ".join(f["move"] for f in frames[1:17])
    if len(frames) < 18 or spec["seed"] in bans["seeds"] or digest(opening) in bans["eight"] or digest(longer) in bans["sixteen"]:
        return [], {"overlapping or short game": 1}
    windows = set()
    with (folder/"candidate.jsonl").open() as f:
        for row in map(json.loads,f):
            sample = row.get("residualSample")
            if sample is None:
                continue
            if sample["reason"] != "sampled":
                reasons[sample["reason"]] += 1
                continue
            ply = row["ply"]
            assert 16 <= ply <= 95 and (ply % 2 == 0) == (side=="white")
            window = (ply-16)//10
            if window in windows:
                continue
            assert row["move"] == frames[ply+1]["move"] == sample["native"]
            actions = [row["move"],sample["alternative"]]
            assert set(actions) <= set(safe_menu(row))
            views = [frame[side] for frame in frames[:ply+1]]
            roots = row["roots"] + sample["extra"]
            assert len(roots) == len(set(roots)) == 128
            assert all(observation(FowBoard(fen),side=="white") == views[-1] for fen in roots)
            charge = frames[ply]["clocks"][ply%2] + 2.0 - frames[ply+1]["clocks"][ply%2]
            assert 0 <= charge < frames[ply]["clocks"][ply%2]
            # Include serialization, tournament driver and post-commit work in the clock charge.
            headroom = min(sample["headroom"],row["budgetSeconds"]-.01-max(charge,row["decisionSeconds"]))
            if headroom <= .05:
                reasons["no usable clock after delivery"] += 1
                continue
            windows.add(window)
            start = monotonic()
            try:
                result = model.choose(row,views,actions,roots,start+headroom-.05)
            except ValueError as exc:
                if str(exc) != "All roots terminal":
                    raise
                result = dict(choice=0,stages=[])
                reasons["all search roots terminal"] += 1
            elapsed = monotonic()-start
            stages = result["stages"]
            assert [s["n"] for s in stages] in ([],[32],[32,128])
            # Retain exactly the last fully completed stage. Both arms share its 32-board calculation.
            stages = [s for s in stages if s["seconds"] < headroom-.05]
            deep = stages[0]["choice"] if stages else 0
            checked = stages[-1]["choice"] if stages else 0
            delivered = elapsed <= headroom
            if not delivered:
                reasons["missed delivery reserve"] += 1
                checked = deep
            reasons["completed "+str(stages[-1]["n"] if stages else 0)] += 1
            rows.append(dict(folder=str(folder.relative_to(ROOT)),seed=spec["seed"],side=side,opening=opening,
                             digest=row["digest"],ply=ply,actions=actions,deep=deep,wide=checked,delivered=delivered,
                             stages=stages,seconds=elapsed,nativeCharge=charge,headroom=headroom))
    return rows, dict(reasons)


def worker(task):
    cpus, games, p, bans = task
    os.sched_setaffinity(0,cpus)
    import resource
    cap = 8 * 1024**3
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (min(cap,hard) if hard>=0 else cap,hard))
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    from benchmarks.strategic_options.wide_policy_reuse import Reuse
    model = Reuse(ROOT/p["library"], ROOT/p["model"])
    rows, counts = [], Counter()
    for folder,spec in games:
        decisions,reasons = score_game(model, ROOT/folder,spec,bans)
        rows.extend(decisions)
        counts.update(reasons)
    return rows,dict(counts)


def run(p):
    for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    with compute_slot(p["id"]):
        out = ROOT/p["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            pins = {**p["hashes"],**p["remoteHashes"]}
            for name,h in pins.items():
                assert sha(ROOT/name)==h,name
            save(out/"pins.json",pins)
            study = ROOT/p["source"]
            origin = read(study/"protocol.json")
            assert sha(ROOT/p["originPlan"]) == p["sourcePlanHash"] and origin == read(ROOT/p["originPlan"])
            receipt = read(study/"review.json")
            assert receipt["diagnosticOnly"] and receipt["games"] == 100 and receipt["failures"] == 0
            bans = {k:set(v) for k,v in read(ROOT/p["exclusions"]).items() if k in ("seeds","eight","sixteen")}
            pool = [(str((study/g["arm"]/g["id"]/"game").relative_to(ROOT)),g)
                    for g in origin["games"] if g["stage"]=="population"]
            assert len(pool)==96
            pool.sort(key=lambda x:digest(x[0]))
            hw = hardware(p["resources"],16)
            lanes = hw["lanes"]
            save(out/"hardware.json",hw)
            # Child workers inherit the remote launcher's CPU mask and can pin to the study lanes.
            tasks = [(lane,pool[i::len(lanes)],p,bans) for i,lane in enumerate(lanes)]
            rows, counts = [],Counter()
            with ProcessPoolExecutor(max_workers=len(tasks),mp_context=multiprocessing.get_context("spawn")) as workers:
                for batch,frequencies in workers.map(worker,tasks):
                    rows.extend(batch)
                    counts.update(frequencies)
            rows.sort(key=lambda r:(digest(r["folder"]),r["ply"]))
            seeds,openings = set(),set()
            sides = Counter()
            selected = []
            for r in rows:
                if r["deep"]==r["wide"] or r["seed"] in seeds or r["opening"] in openings or sides[r["side"]]>=8:
                    continue
                selected.append(r)
                sides[r["side"]]+=1
                seeds.add(r["seed"])
                openings.add(r["opening"])
            save(out/"selection.json",dict(registered=selected, observations=rows, counts=dict(counts)))
            save(out/"review.json", dict(positions=len(rows),sampledGames=sum(1 for f,s in pool if any(r["folder"]==f for r in rows)),
                 medianHeadroom=median(r["headroom"] for r in rows) if rows else None,
                 anyDifference=sum(r["deep"]!=r["wide"] for r in rows),registered=len(selected),bySide=dict(sides),
                 deliveryMisses=counts["missed delivery reserve"],counts=dict(counts)))
            for name,h in pins.items():
                assert sha(ROOT/name)==h,name
            if selected:
                from benchmarks.strategic_options.residual_returns import register
                register(p,out,selected)
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    run(read(parser.parse_args().plan))
