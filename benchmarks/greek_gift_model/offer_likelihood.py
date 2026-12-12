"""Measure support for an observed offer by searching as the player making it."""
from concurrent.futures import ThreadPoolExecutor
from math import exp, isfinite, log
from pathlib import Path
import sys
import time
from types import SimpleNamespace

from benchmarks.greek_gift_model.escape_continuations import prepare_engine, base
from benchmarks.greek_gift_model.hidden_reply_siblings import HERE, PANEL
from benchmarks.v5_deadline_reserve.player import Worker, wire
from referee import FowBoard, fow_moves

DESIGN = HERE / "offer_likelihood_protocol.json"


def private_white_input(case):
    frames = case["prefix"]
    board = FowBoard()
    turns = []
    for ply, frame in enumerate(frames[:-1]):
        actual = frames[ply+1]["move"]
        if board.turn:
            legal = {m.uci() for m in fow_moves(board)}
            assert actual in legal
            turns.append(dict(views=[f["white"] for f in frames[max(0,ply-1):ply+1]],
                              action=actual, legal=sorted(legal), clock=frame["clocks"][0]))
        board.push(board.parse_uci(actual))
    assert len(turns) == 10 and turns[-1]["action"] == "f1c4"
    return turns


def run_private(binary, turns, seed, rounds):
    cfg = SimpleNamespace(brain=str(binary), engine=str(base.ENGINE), seed=seed, rounds=rounds)
    bot = Worker(cfg, "candidate", "w")
    prior = "-"
    scores = []
    try:
        for index, turn in enumerate(turns, 1):
            start = time.monotonic()
            bank = turn["clock"]
            deadline = start + bank - min(2., bank*.25)
            bot.send(wire(index, prior, "-", bank, deadline, turn["views"]))
            row = bot.read(deadline+2)
            assert row and row["seq"] == index and row["choice"] in turn["legal"]
            policy = row.get("strategy")
            assert isinstance(policy,dict) and set(policy) <= set(turn["legal"]) and all(
                isfinite(v) and 0 <= v <= 1 for v in policy.values())
            assert abs(sum(policy.values())-1)<.001
            probability = policy.get(turn["action"], 0.)
            scores.append(dict(action=turn["action"], played=row["choice"], probability=probability,
                               legal=len(turn["legal"]), mixed=.8*probability+.2/len(turn["legal"]),
                               rounds=row["iterations"], positions=row["positions"],
                               wallSeconds=time.monotonic()-start))
            prior = turn["action"]
    finally:
        bot.close()
    return scores


def grade(rows, fatal):
    books = {}
    for key, values in (("finalOffer", [log(r["scores"][-1]["mixed"]) for r in rows]),
                        ("allWhiteActions", [sum(log(t["mixed"]) for t in r["scores"]) for r in rows])):
        weights = [exp(v-max(values)) for v in values]
        masses = [sum(w for w,r in zip(weights,rows,strict=True) if r["world"]==i)/sum(weights) for i in range(6)]
        books[key] = dict(worldMass=masses, fatalMass=masses[fatal])
    return books


def main():
    spec = base.read(DESIGN)
    folder = base.ROOT/"results"/spec["id"]
    folder.mkdir(exist_ok=False)
    source = PANEL/"earlier-worlds/six-world-teacher/cases.json"
    cases = base.read(source)["cases"]
    binary, pins = prepare_engine()
    base.save(folder/"protocol.json", spec)
    base.save(folder/"inputs.json", dict(cases=base.hash_file(source), design=base.hash_file(DESIGN),
                                        code=base.hash_file(Path(__file__)), binary=pins))
    work = [(c["id"], c["world"], private_white_input(c), seed, rounds)
            for seed in spec["seeds"] for rounds in (64,0) for c in cases]
    def run(task):
        gid, world, private, seed, rounds = task
        row = dict(id=gid, world=world, seed=seed, fixedRounds=rounds)
        try:
            row["scores"] = run_private(binary, private, seed, rounds)
        except Exception as exc:
            row["error"] = repr(exc)
        base.save(folder/f"{gid}-{seed}-{rounds}.json", row)
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(run, work))
    sealed = folder/"predictions.json"
    base.save(sealed, rows)
    errors = [r for r in rows if "error" in r]
    if errors:
        base.save(folder/"result.json", dict(status="incomplete private policies", failed=errors, advance=False))
        return
    origin = PANEL/"earlier-worlds/six-world-teacher/roster.json"
    worlds = sorted(base.read(origin)["worlds"].items())
    fatal = [i for i,(_,w) in enumerate(worlds) if w["immediate"]["e6c4"]=="loss"]
    assert len(fatal)==1 and len(worlds)==6
    reports = []
    for seed in spec["seeds"]:
        for rounds in (64,0):
            subset = [r for r in rows if (r["seed"],r["fixedRounds"])==(seed,rounds)]
            assert len(subset)==12
            reports.append(dict(seed=seed, fixedRounds=rounds, **grade(subset,fatal[0])))
    result = dict(completed=len(rows), fatal=fatal[0], prior=1/6, comparisons=reports,
                  predictionHash=base.hash_file(sealed), advance=all(r["finalOffer"]["fatalMass"]>1/6+1e-12 for r in reports))
    base.save(folder/"result.json", result)
    print(result,flush=True)


if __name__ == "__main__":
    with base.compute_slot("Search under each hypothetical White history before the bishop offer"):
        main()
