"""Compare two Black moves across every private history at a small exact belief."""
from collections import defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.expert_choice_study import (
    compute_slot, continuation, read, replay_private_prefix, shared, state,
)
from benchmarks.greek_gift_model.audit_expert_forks import check_game


def paired_branches(plan, case, laboratory, reference, out, seed, qualification):
    rounds = 8 if qualification else 0
    if qualification:
        with ExitStack() as scope:
            _, _, released = replay_private_prefix(plan, case, reference, rounds, scope)
    with ExitStack() as scope:
        game, seats, prefix = replay_private_prefix(plan, case, laboratory, rounds, scope)
        if qualification:
            assert prefix == released
        assert prefix[-1]["positions"] == 6
        assert game.board.fen(en_passant="fen", promoted=True) == case["fen"]
        shared.save(out / "endpoint.json", dict(prefix=prefix, world=case["world"], id=case["id"],
                                               history=case["pathHash"], fen=case["fen"]))
        tags = ["native", "expert"]
        random.Random(seed).shuffle(tags)
        arms, scores = {}, {}
        for tag in tags:
            move = case["expert"] if qualification else case[tag]
            arms[tag] = continuation(game, seats, case, move, seed, out, tag, qualification)
            if not qualification:
                scores[tag], _ = check_game(case, out/(tag+".json.gz"), move, arms[tag]["outcome"])
        a, b = arms["expert"], arms["native"]
        assert a["probes"] == b["probes"] and a["postDecisionClocks"] == b["postDecisionClocks"]
        for i, j in zip(a["snapshot"], b["snapshot"], strict=True):
            assert i["seq"] == j["seq"] and i["workers"] == j["workers"]
        if qualification:
            assert a["moves"] == b["moves"] and a["outcome"] == b["outcome"] and not a["outcome"].get("failedSide")
        shared.save(out / "branches.json", dict(seed=seed, arms=arms))
        return dict(id=case["id"], world=case["world"], path=case["pathHash"], seed=seed,
                    histories=case["histories"], scores=scores, fresh=prefix[-1]["choice"],
                    outcomes={tag: arm["outcome"] for tag, arm in arms.items()})


def summarize(rows):
    assert len({r["id"] for r in rows}) == len({r["seed"] for r in rows}) == len(rows) == 12
    cells = defaultdict(list)
    for row in rows:
        cells[row["world"]].append(row)
    assert set(cells) == set(range(6))
    worlds, failures = [], []
    for world, trials in sorted(cells.items()):
        assert len(trials) == 2 and trials[0]["histories"] == trials[1]["histories"]
        scores = {tag: sum(r["scores"][tag] for r in trials) for tag in ("native","expert")}
        worlds.append(dict(world=world, points=scores, histories=trials[0]["histories"],
                           gain=scores["expert"]-scores["native"]))
        failures.extend((r["id"],tag,end) for r in trials for tag,end in r["outcomes"].items() if end.get("failedSide"))
    points = {tag: sum(w["points"][tag] for w in worlds) for tag in ("native","expert")}
    gain = points["expert"]-points["native"]
    weighted = sum(w["histories"]*w["gain"]/2 for w in worlds)/sum(w["histories"] for w in worlds)
    return dict(status="complete", games=24, pairs=12, points=points, worlds=worlds, forfeits=failures,
                equalWorldGainPerGame=gain/12, historyWeightedGainPerGame=weighted,
                leaveOneWorldOutGainPerGame=[(gain-w["gain"])/10 for w in worlds],
                broaderTeacherStudyQualified=not failures and gain>=2 and sum(w["gain"]>0 for w in worlds)>=2)


def run(path, plan, cases):
    assert state() == 1 and len(cases) == 12
    for name, digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert shared.sha(ROOT/name) == digest, name
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    allocation = shared.hardware(plan["resources"], len(cases))
    shared.save(out/"allocation.json", allocation)
    lanes = shared.bounded.LANES = allocation["lanes"]
    for stage, indices in (("qualification",[0,11]), ("forks",list(range(12)))):
        def one(index, lane):
            dest = out/stage/str(index)
            dest.mkdir(parents=True, exist_ok=False)
            run = shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),stage,str(index)],
                                           dest/"worker",lane,timeout=3600)
            if run["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True, row=read(dest/"receipt.json"))

        def publish(row):
            with (out/(stage+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(row), file=stream)

        done = shared.schedule(indices, lanes, one, publish)
        errors = [r for r in done if not r["ok"]]
        if errors or len(done) != len(indices):
            shared.save(out/"result.json", dict(status="execution failure", stage=stage, closed=done))
            raise RuntimeError(f"Incomplete {stage}")
        if stage == "forks":
            shared.save(out/"result.json", summarize([r["row"] for r in done]))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    roster = read(ROOT/plan["roster"])
    design = ROOT/plan["design"]
    assert roster["protocolHash"] == shared.sha(design)
    if len(sys.argv) == 2:
        with compute_slot("Play both moves across all six compatible worlds"):
            run(path, plan, roster["cases"])
    else:
        stage, i = sys.argv[2], int(sys.argv[3])
        assert stage in ("qualification","forks")
        frozen = ROOT / plan["frozenExperiment"]
        os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(frozen/"model"),
                          FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                          FOW_PRIOR_PYTHON=str(ROOT/plan["modelPython"]), OMP_NUM_THREADS="1",
                          MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        case = roster["cases"][i]
        dest = ROOT/plan["output"]/stage/str(i)
        fixed = stage == "qualification"
        seed = read(design)["seeds"]["qualification"]+4*i if fixed else case["futureSeeds"][0]
        row = paired_branches(plan, case, ROOT/plan["laboratory"], frozen/"brain", dest, seed, fixed)
        shared.save(dest/"receipt.json", row)
