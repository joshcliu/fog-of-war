"""Fit private follow-up policies on hypothetical boards and evaluate them on disjoint worlds."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import random
from statistics import median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess.engine
import numpy as np
from referee import FowBoard, position_key
from uniform_random import ObservationTracker
from benchmarks.branch_iteration.population_return_review import bounds
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha
from reference.evaluator import Stockfish
from research.observation_planner import Reply, Simulator, compatible_boards
from research.private_policy_tree import Plan, crossfit


def fixture():
    samples = []
    for world in range(8):
        # Every complete view is unique. Square a1 alone identifies the winning follow-up.
        sign = (world // 2) % 2
        observation = ("K" if sign else "-") + str(world)
        opts = {"a": float(sign), "b": float(1-sign), "quiet": 0.25}
        samples.append([Reply(None, (observation, "--"), opts, "quiet")])
    score, folds = crossfit(samples)
    assert score["tree"] == 1 and score["lookup"] == .25 and score["constant"] == .5
    assert all(f["plan"]["test"] is not None and f["lookupHits"] == 0 for f in folds)
    hidden = [[Reply(None, ("--", "--"), r.values, "quiet") for r in group] for group in samples]
    h, _ = crossfit(hidden)
    assert h["tree"] == .5 and h["informed"] == 1
    assert Plan("illegal").decision(samples[0][0]) == "quiet"
    terminals, _ = crossfit([[Reply(1, (), {}, None)], [Reply(0, (), {}, None)]] * 2)
    assert all(x == .5 for x in terminals.values())
    return {"observable":score, "indistinguishable":h, "terminal":terminals}


class PrivatePrior(RolloutOpponent):
    def __init__(self, path):
        super().__init__(path)
        # Reuse the parameter-free private feature construction with the independently checked float64 network.
        weights = {k: v.astype(np.float64) for k, v in self.prior.weights.items()}
        self.prior = lambda features: dict(zip(features["legal"], reference(features, weights), strict=True))


def order_key(seed, fen):
    return hashlib.sha256(f"{seed}|{fen}".encode()).digest()


def select_worlds(spec, proposal, plan):
    game = Path(spec["directory"])
    color = "white" if spec["white"] else "black"
    tracker = ObservationTracker(spec["white"])
    # Only read own observations and recorded own moves up through this decision.
    frames = read(game / "replay.json")["frames"]
    for i in range(spec["ply"]+1):
        tracker.observe(frames[i][color])
        if i < spec["ply"] and i % 2 == int(not spec["white"]):
            tracker.record_move(chess.Move.from_uci(frames[i+1]["move"]))
    menu = tuple(sorted(m.uci() for m in tracker.legal_moves()))
    with (game / "opponent.jsonl").open() as stream:
        trace, = [r for r in map(json.loads, stream) if r["ply"] == spec["ply"]]
    assert trace["move"] == proposal["actions"]["native"] and trace["source"] == "search" and not trace.get("error")
    assert tuple(proposal["menu"]) == menu and set(proposal["actions"].values()) <= set(menu)
    boards, _ = compatible_boards(trace["roots"], tracker.current, spec["white"], menu)
    prior_keys = {position_key(FowBoard(f)) for f in proposal["roots"]}
    seed = f'{plan["resources"]["seed"]}|{spec["id"]}'
    unique = {}
    for b in boards:
        key = position_key(b)
        if key not in prior_keys:
            fen = b.fen(promoted=True,en_passant="fen")
            if key not in unique or fen < unique[key]:
                unique[key] = fen
    return sorted(unique.values(), key=lambda f:order_key(seed,f))[:plan["resources"]["maxWorlds"]]


def decide(item, plan):
    cohort, spec, proposal_path = item
    private = read(proposal_path)
    native, four = private["actions"]["native"], private["actions"]["diverse"]
    base = dict(cohort=cohort, id=spec["id"], group=spec["seed"], native=native, four=four)
    arms = ("constant", "tree", "lookup", "informed")
    if native == four:
        return dict(**base, status="agreement", choices=dict.fromkeys(arms, native))
    fens = select_worlds(spec, private, plan)
    if len(fens) < 4:
        return dict(**base, status="insufficient unused worlds", fens=fens, choices=dict.fromkeys(arms, native))
    rng = random.Random(f'{plan["resources"]["seed"]}|{spec["id"]}')
    qs = [rng.random() / 2 for _ in fens]
    started = perf_counter()
    sf = Stockfish(plan["engine"])
    engine_call = sf.engine.analyse
    def deeper(board, limit, **kwargs):
        return engine_call(board, chess.engine.Limit(depth=plan["resources"]["depth"]), game=object(), **kwargs)
    sf.engine.analyse = deeper
    try:
        simulator = Simulator(PrivatePrior(plan["model"]), sf, spec["ply"])
        values, folds = {}, {}
        for move in (native, four):
            samples = []
            for fen, q in zip(fens, qs, strict=True):
                b = FowBoard(fen)
                samples.append([simulator.observe_reply(b, move, prob) for prob in (q,q+.5)])
            values[move], folds[move] = crossfit(samples)
        choices = {arm: four if values[four][arm] > values[native][arm]+1e-12 else native for arm in arms}
        return dict(**base, status="evaluated", fens=fens, values=values, folds=folds, choices=choices,
                    seconds=perf_counter()-started, calls=sf.calls, castleFallbacks=sf.castle_fallbacks)
    finally:
        sf.close()


def freeze(path, plan, out):
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    inputs = {Path(path),Path(__file__), Path("research/private_policy_tree.py"), Path(plan["engine"]),
        Path(plan["model"]), Path("reference/evaluator.py"),Path("research/observation_planner.py"),
        Path("benchmarks/opponent_portfolio/rollout_opponent.py"),Path("benchmarks/opponent_portfolio/review_fidelity.py"),
        Path("vendor/mit-starter/referee.py"), Path("vendor/mit-starter/uniform_random.py")}
    items = []
    for cohort in ("historical","fresh"):
        cases_file, games_file = map(Path, plan[cohort])
        inputs.update((cases_file,games_file))
        specs = {r["spec"]["id"]: r["spec"] for r in read(cases_file) if r["status"] == "complete"}
        for case in read(games_file)["cases"].values():
            spec = specs.pop(case["id"])
            source = cases_file.parent / case["id"] / "private-plan.json"
            assert read(source)["actions"] == case["policy"]
            items.append((cohort,spec,source))
            game = Path(spec["directory"])
            inputs.update((source,game/"opponent.jsonl",game/"replay.json"))
        assert not specs
    save(out/"pins.json",{str(x.resolve().relative_to(ROOT)): sha(x) for x in sorted(inputs)})
    save(out/"fixtures.json",fixture())
    with ProcessPoolExecutor(plan["resources"]["workers"]) as workers:
        rows = list(workers.map(partial(decide,plan=plan),items))
    save(out/"choices.json",rows)
    summary = {}
    for cohort in ("historical","fresh"):
        subset = [r for r in rows if r["cohort"]==cohort]
        tested = [r for r in subset if r["status"]=="evaluated"]
        summary[cohort] = dict(statuses=Counter(r["status"] for r in subset),
            changes={a:sum(r["choices"][a]!=r["native"] for r in subset) for a in subset[0]["choices"]},
            testsSelected=sum(f["plan"]["test"] is not None for r in tested for fs in r["folds"].values() for f in fs),
            secondsMedian=median(r["seconds"] for r in tested) if tested else None,
            worldsMedian=median(len(r["fens"]) for r in tested) if tested else None)
    save(out/"freeze.json",dict(sha256=sha(out/"choices.json"),panels=summary))
    print(summary)


def evaluate(cohort, plan, out):
    result_dir = Path(read(plan[cohort][1])["output"])
    job_plan = read(plan[cohort][1])
    audit = result_dir/"wire-review.json"
    assert read(audit)["cleanExits"] == len(job_plan["jobs"])*2
    assert read(out/"freeze.json")["sha256"] == sha(out/"choices.json")
    cases = [r for r in read(out/"choices.json") if r["cohort"]==cohort]
    outcomes = defaultdict(dict)
    for job in job_plan["jobs"]:
        case = job_plan["cases"][str(job["parent"])]
        report = read(result_dir / f"branch-{job['index']:04d}" / "result.json")
        assert report["status"]=="complete" and report["job"]==job and report["result"] in ("1-0","0-1","1/2-1/2")
        score = .5 if report["result"]=="1/2-1/2" else float((report["result"]=="1-0")== (case["side"]=="white"))
        key = (job["opponent"],case["id"],case["actions"][job["action"]])
        assert job["repeat"] not in outcomes[key]
        outcomes[key][job["repeat"]] = score
    result = {}
    for opponent in job_plan["opponents"]:
        totals = Counter()
        paired = defaultdict(list)
        for r in cases:
            moves = dict(native=r["native"],four=r["four"],**r["choices"])
            points = {}
            for arm, move in moves.items():
                ys = outcomes[opponent,r["id"],move]
                assert set(ys)==set(range(job_plan["repeats"]))
                points[arm] = sum(ys.values())
                totals[arm] += points[arm]
            for arm in moves.keys()-{"tree"}:
                paired[arm].append((r["group"],(points["tree"]-points[arm])/job_plan["repeats"]))
        result[opponent] = dict(points=totals,denominator=len(cases)*job_plan["repeats"],
                                treeMinus={k: bounds(v) for k,v in paired.items()})
    switches = sum(r["choices"]["tree"]!=r["native"] for r in cases)
    passed = switches>=4 and all(r["treeMinus"]["native"]["paired95"][0]>0 and
                                 r["points"]["tree"]>=r["points"]["lookup"] for r in result.values())
    save(out/(cohort+"-score.json"),dict(scores=result, switches=switches, qualified=cohort=="fresh" and passed))
    print({k:r["points"] for k,r in result.items()})


if __name__=="__main__":
    path,stage=sys.argv[1:]
    plan=read(path)
    with compute_slot(plan["id"]+"-"+stage):
        if stage=="freeze":
            freeze(path,plan,Path(plan["output"]))
        elif stage in ("historical","fresh"):
            evaluate(stage,plan,Path(plan["output"]))
        else:
            raise ValueError("Unknown stage")
