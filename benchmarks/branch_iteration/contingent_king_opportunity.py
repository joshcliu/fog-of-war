"""Audit how often a four-ply win exists on the physical board with its original draw history."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.early_trap.attack_survey import AttackOracle
from research.contingent_king_search import child, search_world, shared_plan, verify


def examine(item, library):
    case, private = item
    b = FowBoard()
    reps = Counter({position_key(b): 1})
    replay = ROOT / case["folder"] / "replay.json"
    frames = read(replay)["frames"]
    for frame in frames[1:case["ply"] + 1]:
        b.push_uci(frame["move"])
        reps[position_key(b)] += 1
    assert frames[case["ply"] + 1]["move"] == case["native"]
    assert observation(b, b.turn) == observation(FowBoard(case["roots"][0]), b.turn)
    assert sorted(case["menu"]) == sorted(m.uci() for m in fow_moves(b))
    oracle = AttackOracle(library)
    winning = {}
    for action in case["menu"]:
        plan = shared_plan([search_world(b, action, reps, oracle)])
        if plan:
            horizon, replies = plan
            assert verify(b, action, replies, reps) == "win"
            winning[action] = horizon
    example = None
    if private["chosen"] != case["native"]:
        move = b.parse_uci(private["chosen"])
        after, counts = child(b, move, reps)
        example = {}
        for reply in fow_moves(after):
            last, ledger = child(after, reply, counts)
            end = outcome(last, ledger)
            example[reply.uci()] = dict(end=end, winningCaptures=sorted(
                m.uci() for m in fow_moves(last) if m.to_square == last.king(not last.turn)))
    return dict(id=case["id"], panel=case["panel"], native=case["native"], winning=winning,
                one=list(private["one"]), shared=list(private["shared"]), example=example,
                sourceDigest=sha(replay))


def describe(rows):
    return dict(positions=len(rows), physicalWins=sum(bool(r["winning"]) for r in rows),
                nativeWins=sum(r["native"] in r["winning"] for r in rows),
                gainsAvailable=sum(bool(r["winning"]) and r["native"] not in r["winning"] for r in rows),
                deepOnly=sum(bool(r["winning"]) and min(r["winning"].values()) > 2 for r in rows),
                gainsWithSingleBoardProposal=sum(r["native"] not in r["winning"] and
                    bool(set(r["one"]) & r["winning"].keys()) for r in rows),
                gainsWithFourBoardProposal=sum(r["native"] not in r["winning"] and
                    bool(set(r["shared"]) & r["winning"].keys()) for r in rows))


def main(path):
    plan = read(path)
    parent, out = Path(plan["parent"]), Path(plan["output"])
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        library = ROOT / read(parent / "protocol.json")["oracle"]
        inputs = [Path(path), Path(__file__), parent / "private-inputs.json", parent / "policies.json",
                  Path("research/contingent_king_search.py"), library]
        save(out / "pins.json", {str(f.resolve().relative_to(ROOT)): sha(f) for f in inputs})
        items = [(c, p) for c, p in zip(read(parent / "private-inputs.json"), read(parent / "policies.json"),
                                        strict=True) if p["status"] == "complete"]
        with ProcessPoolExecutor(3) as pool:
            rows = list(pool.map(partial(examine, library=library), items))
        save(out / "cases.json", rows)
        result = {k: describe([r for r in rows if r["panel"] == k]) for k in ("ordinary", "enriched")}
        save(out / "result.json", result)
        print(result)


if __name__ == "__main__":
    main(sys.argv[1])
