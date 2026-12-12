"""Seal fresh strength openings and preserve the original high-concurrency failure."""
import json
from pathlib import Path

from build import HERE, ROOT, engine
from register import openings

PLANS = ROOT / "benchmarks/plans"
ORIGINAL = "sketch5-v7-group-scheduler-overnight-2026-11-23-v1"
STREAM = "sketch5-v7-streaming-group-scheduler-2026-11-23-v1"
PROTECTED = "sketch5-v7-group-scheduler-admission-2026-11-23-v1"
STREAM_V2 = STREAM.removesuffix("v1") + "v2"
STAGES = {"safety": 4, "screen": 25, "confirm": 50, "field": 16, "replication": 16}


def read(path):
    return json.loads(path.read_bytes())


def new_openings():
    used = set()
    for file in [*PLANS.glob("*.json"), ROOT / "benchmarks/v7_belief_tail/match-200-protocol.json"]:
        if file.stem == PROTECTED:
            continue
        p = read(file)
        if not isinstance(p, dict):
            continue
        for key, seq in p.items():
            if "openings" in key.lower() and isinstance(seq, list):
                used.update(tuple(v[:4]) for v in seq if isinstance(v, list) and all(isinstance(m, str) for m in v))
        for key in ("training", "diagnostic"):
            seq = p.get(key, [])
            if isinstance(seq, list):
                used.update(tuple(v["opening"]) for v in seq if isinstance(v, dict) and "opening" in v)
    return iter(openings(used))


def main():
    fresh = new_openings()
    for source, name, impl in [(ORIGINAL, PROTECTED, "frozen-preview"), (STREAM, STREAM_V2, "streaming-preview")]:
        plan = read(PLANS / (source + ".json"))
        plan.update(id=name, output="results/" + name, previousStudy="results/" + ORIGINAL,
                    amends=source, implementation=impl, startupSlots=1)
        plan["resources"] = dict(plan["resources"], maximumWorkers=8)
        plan["admission"] = ("One bot initialization at a time before clocks start, at most eight disjoint two-core matches. "
                             "Unmodified inner Stockfish and referee deadlines. After a zero-ply forfeit or a startup failure, "
                             "close the remaining in-flight games, stop new starts and preserve every outcome.")
        for script in ("protected_study.py", "register_protected.py", "stream_study.py", "register_stream.py",
                       "stream.inc", "witness.inc", "review_stream.py"):
            file = HERE / script
            plan["hashes"][str(file.relative_to(ROOT))] = engine.digest(file)
        if impl == "frozen-preview":
            plan["infrastructureRepair"] = ("Use the exact three previously qualified, wire-tested Linux archives. "
                "Copy the frozen binary and table, verify identical rebuilt archive hashes and repeat parity and smoke tests. "
                "Use fresh opening pairs, seed ranges and safety. Never combine scores with the startup-affected screen.")
            for stage, count in STAGES.items():
                plan[stage + "Openings"] = [next(fresh) for _ in range(count)]
                plan[stage + "Seed"] += 81000000
            plan["probeSeed"] += 81000000
            plan["bootstrapSeed"] += 81000000
            for n in ("model.hpp", "model.json", "brain", "build.json", "packages.json", "diagnostic.json"):
                f = ROOT / plan["previousStudy"] / n
                plan["remoteHashes"][str(f.relative_to(ROOT))] = engine.digest(f)
        else:
            plan["infrastructureRepair"] = "Preserve the unplayed v1 streaming roster, thresholds, model and seeds; amend only host admission before its first test."
        target = PLANS / (name + ".json")
        body = json.dumps(plan, indent=2) + "\n"
        if target.exists():
            assert target.read_text() == body
        else:
            target.write_text(body)
        print(name)


if __name__ == "__main__":
    main()
