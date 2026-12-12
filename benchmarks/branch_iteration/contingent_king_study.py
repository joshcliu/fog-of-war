"""Discover short private winning plans, freeze all choices, then check their real positions."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle, label
from benchmarks.submission_composition.study import read, save, sha
from research.contingent_king_search import Witness, child, root_search, search_world, shared_plan, verify
from research.observation_planner import compatible_boards


def freeze_inputs(plan):
    cases, files = [], set()
    for folder in map(Path, plan["ordinary"]):
        files.add(folder / "cases.json")
        for row in read(folder / "cases.json"):
            if row["status"] != "complete":
                continue
            s = row["spec"]
            path = folder / s["id"] / "private-plan.json"
            files.add(path)
            private = read(path)
            cases.append(dict(id=s["id"], panel="ordinary", seed=s["seed"], ply=s["ply"],
                              folder=s["directory"], roots=private["roots"], menu=private["menu"],
                              native=private["actions"]["native"]))
    sources = Path(plan["enriched"])
    files.add(sources)
    for row in read(sources):
        if not row["first"]:
            continue
        g, first = row["game"], row["first"]
        path = Path(g["folder"]) / "opponent.jsonl"
        files.add(path)
        with path.open() as stream:
            record, = [r for r in map(json.loads, stream) if r["ply"] == first["ply"]]
        menu = sorted(record["kingGuard"]["counts"])
        # The actor's private trace already contains compatible sampled worlds and the legal menu.
        # Use its own observation implied by each root and require agreement across roots.
        view = observation(FowBoard(record["roots"][0]), g["side"] == "white")
        boards, _ = compatible_boards(record["roots"], view, g["side"] == "white", tuple(menu))
        roots = [b.fen(en_passant="fen", promoted=True) for b in boards]
        seed = plan["resources"]["seed"]
        key = lambda fen: hashlib.sha256(f"{seed}|{g['id']}|{fen}".encode()).digest()
        cases.append(dict(id="attack-" + g["id"], panel="enriched", seed=g["seed"], ply=first["ply"],
                          folder=g["folder"], roots=sorted(set(roots), key=key)[:4], menu=menu,
                          native=record["move"]))
    return cases, files


def encode(plans):
    return {a: dict(horizon=h, replies=[[*v, move] for v, move in sorted(mapping.items())])
            for a, (h, mapping) in plans.items()}


def decode(record):
    return {(before, after): a for before, after, a in record["replies"]}


def scan(case, library):
    if len(case["roots"]) < 4:
        return dict(id=case["id"], status="insufficient roots")
    assert len(set(case["roots"])) == 4
    boards = [FowBoard(f) for f in case["roots"]]
    assert len({(b.turn, observation(b, b.turn)) for b in boards}) == 1
    assert case["native"] in case["menu"]
    oracle = AttackOracle(library)
    start = perf_counter()
    single, shared, upper = root_search(boards, case["menu"], oracle)
    elapsed = perf_counter() - start
    choice = case["native"]
    if shared and choice not in shared:
        choice = min(shared, key=lambda a: (shared[a][0], a))
    for i, b in enumerate(boards):
        positives = list(shared.items()) + (list(single.items()) if i == 0 else [])
        for a, (_, policy) in positives:
            assert verify(b, a, policy, Counter({position_key(b): 1})) == "win", (case["id"], a)
    return dict(id=case["id"], status="complete", chosen=choice, one=encode(single),
                shared=encode(shared), informed=upper, seconds=elapsed)


def factual(item, library):
    case, sealed = item
    if sealed["status"] != "complete":
        return None
    frames = read(Path(case["folder"]) / "replay.json")["frames"]
    b = FowBoard()
    ledger = Counter({position_key(b): 1})
    for frame in frames[1:case["ply"] + 1]:
        b.push_uci(frame["move"])
        ledger[position_key(b)] += 1
    assert outcome(b, ledger) is None and {m.uci() for m in fow_moves(b)} == set(case["menu"])
    assert observation(b, b.turn) == observation(FowBoard(case["roots"][0]), b.turn)
    assert frames[case["ply"] + 1]["move"] == case["native"]
    oracle = AttackOracle(library)
    wins = {a: verify(b, a, decode(policy), ledger) for a, policy in sealed["shared"].items()}
    native = case["native"]
    native_proof = shared_plan([search_world(b, native, ledger, oracle)])
    if native_proof:
        assert verify(b, native, native_proof[1], ledger) == "win"
    return dict(id=case["id"], certificates=wins, nativeForced=native_proof is not None)


def fixture_audit(library):
    oracle = AttackOracle(library)
    # Exhaustively compute each first move under the independent referee on a small KQvK game.
    results = []
    for clock in (0, 98, 99):
        b = FowBoard(f"k7/8/1QK5/8/8/8/8/8 w - - {clock} 54")
        ledger = Counter({position_key(b): 1})
        fast, _, _ = root_search([b], [m.uci() for m in fow_moves(b)], oracle)
        slow = {}
        for a in fow_moves(b):
            after, counts = child(b, a, ledger)
            end = outcome(after, counts)
            if end:
                if end[0] == "1-0":
                    slow[a.uci()] = {}
                continue
            options = {}
            for reply in fow_moves(after):
                now, reps = child(after, reply, counts)
                end = outcome(now, reps)
                if end:
                    if end[0] == "1-0":
                        continue
                    break
                view = (observation(after, True), observation(now, True))
                wins = {m.uci() for m in fow_moves(now) if label(now, m.uci(), reps) == "W"}
                options[view] = options.get(view, wins) & wins
                if not options[view]:
                    break
            else:
                slow[a.uci()] = options
        assert fast.keys() == slow.keys(), (clock, fast.keys(), slow.keys())
        for a, (_, policy) in fast.items():
            assert verify(b, a, policy, ledger) == "win"
        results.append(dict(clock=clock, eligible=len(fast), horizons=sorted({h for h, _ in fast.values()})))
    assert 4 in results[0]["horizons"] and results[-1]["eligible"] == 0
    view = ("first", "second")
    a = Witness(2, {view: {"e2e4": 4}})
    assert shared_plan([a, Witness(0, {view: {"d2d4": 4}})]) is None
    assert shared_plan([a, Witness(0, {("first", "different"): {"d2d4": 4}})]) is not None
    return results


def run(plan_path):
    plan = read(plan_path)
    folder = Path(plan["output"])
    library = ROOT / plan["oracle"]
    with compute_slot(plan["id"]):
        folder.mkdir(exist_ok=False)
        save(folder / "protocol.json", plan)
        cases, files = freeze_inputs(plan)
        sources = [Path(__file__), Path("research/contingent_king_search.py"), Path(plan_path), library,
                   Path("vendor/mit-starter/referee.py"), Path("benchmarks/early_trap/attack_survey.py"),
                   Path("benchmarks/early_trap/study.py"), Path("research/observation_planner.py")]
        save(folder / "pins.json", {str(f.resolve().relative_to(ROOT)): sha(f) for f in [*files, *sources]})
        save(folder / "private-inputs.json", cases)
        save(folder / "fixtures.json", fixture_audit(library))
        with ProcessPoolExecutor(plan["resources"]["workers"]) as pool:
            sealed = list(pool.map(partial(scan, library=library), cases))
            save(folder / "policies.json", sealed)
            audits = list(pool.map(partial(factual, library=library), zip(cases, sealed, strict=True)))
        save(folder / "factual.json", audits)
        panels = {}
        for panel in ("ordinary", "enriched"):
            allrows = [(c, s, a) for c, s, a in zip(cases, sealed, audits, strict=True) if c["panel"] == panel]
            rows = [(c, s, a) for c, s, a in allrows if a is not None]
            changed = [(c, s, a) for c, s, a in rows if c["native"] != s["chosen"]]
            validated = [(c, s, a) for c, s, a in changed if a["certificates"][s["chosen"]] == "win"]
            new = [(c, s, a) for c, s, a in validated if not a["nativeForced"]]
            panels[panel] = dict(eligible=len(rows), scheduled=len(allrows), one=sum(bool(s["one"]) for _, s, _ in rows),
                shared=sum(bool(s["shared"]) for _, s, _ in rows), informed=sum(bool(s["informed"]) for _, s, _ in rows),
                changed=len(changed), validated=len(validated), newWins=len(new), newWinningSeeds=sorted({c["seed"] for c, _, _ in new}),
                changes=[dict(id=c["id"], native=c["native"], chosen=s["chosen"], actual=a["certificates"][s["chosen"]],
                              nativeForced=a["nativeForced"]) for c, s, a in changed],
                medianSeconds=statistics.median(s["seconds"] for _, s, _ in rows))
        score = panels["ordinary"]
        passed = len(score["newWinningSeeds"]) >= 3 and 2 * score["validated"] >= score["changed"]
        save(folder / "result.json", dict(panels=panels, qualified=passed))
        print({k: {f: v for f, v in p.items() if f != "changes"} for k, p in panels.items()}, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
