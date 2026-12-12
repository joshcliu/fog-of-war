"""Compare observation-conditional, menu-conditional and fixed rollout continuations."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.private_set_study import trace
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_search.rollout_player import load_actor, seed
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.observation_planner import compatible_boards
from research.private_contingency_tree import PrivateTree

PLAN = ROOT / "benchmarks/plans/private-contingency-tree-2026-11-16-v1.json"


def plan_case(job):
    p, case_id, private_file, trace_file, ply, actions = job
    started = time.monotonic()
    private = read(private_file)
    own = load_actor(private["side"] == "white", private)
    row = trace(trace_file, ply)
    assert own.ply == ply and row["source"] == "search" and row["move"] == actions["native"]
    menu = tuple(sorted(m.uci() for m in own.tracker.legal_moves()))
    assert set(actions.values()) <= set(menu)
    boards, excluded = compatible_boards(row["roots"], own.tracker.current, own.white, menu)
    worlds = [b.fen(en_passant="fen", promoted=True) for b in boards]
    assert len(worlds) >= 8
    rng = Random(seed(p["seed"], case_id))
    rng.shuffle(worlds)
    worlds = worlds[:32]
    train, heldout = worlds[::2], worlds[1::2]
    assert not set(train) & set(heldout)
    schedules = [[(rng.randrange(len(pool)), rng.getrandbits(64)) for _ in range(n)]
                 for pool, n in ((train,p["trainingRollouts"]),(heldout,p["evaluationRollouts"]))]
    tree = PrivateTree(Player(ROOT / p["encoder"]), p)
    values = tree.evaluate(own, sorted(set(actions.values())), train, heldout, schedules)
    choices = {"native":actions["native"]}
    for name, rec in values.items():
        assert all(np.isfinite(s) and 0 <= s <= 1 for s in rec["scores"].values())
        choices[name] = min(rec["scores"], key=lambda m:(-rec["scores"][m], m!=actions["native"], m))
    return dict(id=case_id, privateSha=sha(private_file), traceSha=sha(trace_file), choices=choices,
                methods=values, trainingWorlds=train, heldoutWorlds=heldout, excluded=excluded,
                seconds=time.monotonic()-started)


def score(p, archive, out, seal):
    scores = defaultdict(dict)
    for job in archive["jobs"]:
        result = read(ROOT / archive["output"] / f"branch-{job['index']:04d}" / "result.json")
        assert result["job"] == job and result["status"] == "complete"
        case = archive["cases"][str(job["parent"])]
        game = result["result"]
        assert game in ("1/2-1/2", "1-0", "0-1")
        points = .5 if game == "1/2-1/2" else float((game=="1-0") == (case["side"]=="white"))
        key = (case["id"], job["opponent"], case["actions"][job["action"]])
        assert job["repeat"] not in scores[key]
        scores[key][job["repeat"]] = points
    changed = Counter()
    usage = defaultdict(Counter)
    rows = []
    for case in archive["cases"].values():
        path = out / "choices" / (case["id"]+".json")
        assert sha(path) == seal[case["id"]]
        row = read(path)
        choices = row["choices"]
        for method in p["methods"]:
            changed[method] += int(choices[method] != choices["native"])
            usage[method].update(row["methods"][method]["stats"])
        counts = {}
        for opp in archive["opponents"]:
            counts[opp] = {}
            for method, move in choices.items():
                points = scores[case["id"], opp, move]
                assert set(points)==set(range(archive["repeats"]))
                counts[opp][method] = sum(points.values())
        rows.append(dict(id=case["id"],family=case["originSeed"],choices=choices,points=counts))
    panels = {}
    passed = changed["observation"] >= 4 and usage["observation"]["heldout_withVisitedAction"] > 0
    for opp in archive["opponents"]:
        totals = Counter()
        differences = defaultdict(list)
        for row in rows:
            pts = row["points"][opp]
            totals.update(pts)
            differences[row["family"]].append([(pts["observation"]-pts[k])/archive["repeats"]
                                               for k in ("native","flat","menu")])
        sums = np.array([np.sum(v, axis=0) for v in differences.values()])
        sizes = np.array([len(v) for v in differences.values()])
        ids = np.random.default_rng(p["seed"]).integers(len(sizes),size=(10000,len(sizes)))
        boot = sums[ids].sum(1) / sizes[ids].sum(1)[:,None]
        passed &= all(totals["observation"] > totals[k] for k in ("native","flat","menu"))
        panels[opp] = dict(points=dict(totals),maxPoints=len(rows)*archive["repeats"],
                           comparators=["native","flat","menu"], paired95=np.quantile(boot,[.025,.975],axis=0).tolist())
    save(out/"paired.json", rows)
    save(out/"review.json", dict(positions=len(rows),distinctArchivedGames=len(archive["jobs"]),
         changedFromNative=dict(changed), usage={k:dict(v) for k,v in usage.items()}, panels=panels,
         retrospective=True, earnsProspectiveTest=passed))


def main():
    p = read(PLAN)
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    archive = read(ROOT/p["archive"])
    index = {v["spec"]["id"]:v["spec"] for v in read(ROOT/p["cases"])}
    files = [PLAN, Path(__file__), ROOT/p["cases"], ROOT/p["archive"], ROOT/p["encoder"],
             ROOT/"research/private_contingency_tree.py", ROOT/"research/observation_planner.py",
             ROOT/"research/full_menu_player.py", ROOT/"research/private_action_returns.py",
             ROOT/"vendor/mit-starter/referee.py", ROOT/"vendor/mit-starter/uniform_random.py",
             ROOT/"benchmarks/branch_iteration/private_set_study.py", ROOT/"benchmarks/full_menu_search/rollout_player.py"]
    jobs = []
    for case in archive["cases"].values():
        case_id = case["id"]
        private = ROOT/archive["discovery"]/case_id/(case["side"]+"-private.json")
        log = ROOT/index[case_id]["directory"]/"opponent.jsonl"
        assert sha(private)==archive["hashes"][str(private.relative_to(ROOT))]
        files.extend((private,log))
        jobs.append((p,case_id,private,log,case["ply"],case["policy"]))
    assert len(jobs) == 39
    pins = {str(path.relative_to(ROOT)):sha(path) for path in set(files)}
    save(out/"pins.json", pins)
    seal = {}
    with ProcessPoolExecutor(4) as workers:
        for row in workers.map(plan_case,jobs):
            path = out/"choices"/(row["id"]+".json")
            save(path,row)
            seal[row["id"]] = sha(path)
    save(out/"seal.json",seal)
    score(p,archive,out,seal)
    assert all(sha(ROOT/path)==expected for path,expected in pins.items())
    print(read(out/"review.json"))


if __name__ == "__main__":
    with compute_slot("plan future replies from private observation histories"):
        main()
