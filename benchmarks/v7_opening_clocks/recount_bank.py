"""Independently recount fetched reserve games, including actual clock use and fallback moves."""
from collections import Counter, defaultdict
import gzip
import json
from statistics import median
import sys

from benchmarks.greek_gift_model.qualify_opening import ROOT, compute_slot, read, save
from benchmarks.v7_opening_clocks.phase_profile import clocks, hash_file


def check(stage, plan_name="sketch5-v7-fitted-clock-reserve-2026-11-22-v3"):
    frozen = p = read(ROOT / "benchmarks/plans" / (plan_name + ".json"))
    assert p["id"] == plan_name
    out = ROOT / "results" / p["id"]
    assert read(out / "protocol.json") == frozen
    build = read(out / "build.json")
    assert build["brain"] == hash_file(out / "brain")
    if "fixedBinary" in p:
        assert build["brain"] == p["fixedBinary"]
    assert all(hash_file(out / "sources" / f) == h for f, h in build["sources"].items())
    roster = read(out / (stage + "-roster.json"))
    published = [json.loads(line) for line in (out/(stage+"-closed.jsonl")).read_text().splitlines()]
    assert len(roster) == len(published) == (12 if stage == "safety" else 288)
    ids = {r["row"]["id"] for r in published if r["ok"]}
    assert ids == {s["id"] for s in roster} and len(ids) == len(roster)
    seen = set()
    points, failures = Counter(), Counter()
    phase_seconds, phase_banks = defaultdict(list), defaultdict(list)
    causes, charges = defaultdict(Counter), defaultdict(list)
    missing = Counter()
    late_stops = 0
    for spec in roster:
        path = out / stage / spec["id"]
        assert spec == read(path / "spec.json")
        with gzip.open(path / "replay.json.gz", "rt") as stream:
            game = json.load(stream)
        side, arm, opp = spec["color"], spec["arm"], spec["opponent"]
        opposite = "white" if side == "black" else "black"
        key = (side, spec["seed"], arm, opp)
        assert key not in seen
        seen.add(key)
        assert game[side] == "Fogitos " + arm and game[opposite] == "Fogitos " + opp
        clock = p["safetyClock"] if stage == "safety" else p["clock"]
        assert game["timeControl"] == dict(baseSeconds=clock[0], incrementSeconds=clock[1])
        receipt = read(path / "receipt.json")
        own, rival = [receipt["commands"][int(s == "black")] for s in (side, opposite)]
        assert own[own.index("--brain")+1].endswith(frozen["output"] + "/brain")
        assert ("FOGITOS_BANK_RESERVE=on" in own) == (arm == "reserve-clock")
        if opp == "v4":
            assert any(a.endswith("/.build/" + p["id"] + "/launch.py") for a in rival)
        else:
            suffix = frozen["reserveBrain"] if opp == "v6" else frozen["frozenExperiment"] + "/brain"
            assert rival[rival.index("--brain")+1].endswith(suffix)
        base = read(path / "audited.json")
        if "lateStops" in base:
            with gzip.open(path / "isolation.json.gz", "rt") as stream:
                events = json.load(stream)
            delayed = [event for event in events if "extensionSeconds" in event]
            assert len(delayed) == base["lateStops"] == sum("controlError" in e for e in events)
            assert not any(e.get("unresolvedStop") for e in events)
            assert all(all(r["state"] in ("T", "t", "Z") for r in e["processes"]) for e in delayed)
            late_stops += len(delayed)
        pts = .5 if game["result"] == "1/2-1/2" else float((game["result"] == "1-0") == (side == "white"))
        assert game["result"] in ("1-0","0-1","1/2-1/2") and base["points"] == pts
        assert game.get("failedSide") == base["forfeit"]
        points[opp+"-"+arm] += pts
        if base["forfeit"]:
            failures[opp+"-"+arm] += 1
        idx = int(side == "black")
        moves = game["frames"][idx+1::2]
        trace = path / (side+".jsonl.gz")
        if trace.exists():
            with gzip.open(trace, "rt") as stream:
                rows = [json.loads(line) for line in stream]
        else:
            rows = []
        assert len(moves)-1 <= len(rows) <= len(moves) + int(base["forfeit"] == side)
        missing[arm] += int(len(rows) < len(moves))
        total = 0.
        for i, (m, n) in enumerate(zip(moves, rows), 1):
            bank = game["frames"][m["ply"]-1]["clocks"][idx]
            assert n["move"] == m["move"] and abs(bank - n["bank"]) < .0001
            has_clock = "clockReserve" in n
            assert has_clock == (n["decisionSource"] == "search" and arm == "reserve-clock")
            if has_clock:
                prep = n["beliefSeconds"] + n["constructionSeconds"] + .25
                target = min(7., 2. + (bank - n["clockReserve"])/24, bank - n["clockReserve"])
                expected = max(0., target - prep - 1.1 * n["clockBaseLoop"])
                assert abs(expected - n["clockAdded"]) < .0001
                total += n["clockAdded"]
            causes[arm][n["decisionSource"]] += 1
        charges[arm].append(total)
        assert abs(total-base["addedSeconds"]) < .0001
        if stage == "match" and len(moves) >= 40:
            turns = clocks(game, side)
            for a,b in ((1,10),(11,25),(26,40)):
                phase = f"{arm}-{a}-{b}"
                phase_seconds[phase].append(median(t["elapsed"] for t in turns[a-1:b]))
                phase_banks[phase].append(median(t["bank"] for t in turns[a-1:b]))
    report = read(out / (stage+"-summary.json"))
    assert points == report["points"] and sum(failures.values()) == report["forfeits"]
    assert dict(causes) == report["sourceTotals"]
    audit = dict(games=len(roster), points=points, forfeits=failures, sources=causes, missingFinalRows=missing,
                 medianNominalAdded={k:median(v) for k,v in charges.items()},
                 longGamePhase={k:dict(games=len(v), seconds=median(v), bank=median(phase_banks[k]))
                                for k,v in phase_seconds.items()}, brain=build["brain"])
    if "fixedBinary" in p:
        audit["lateStops"] = late_stops
    save(out / (stage+"-independent-audit.json"), audit)
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    with compute_slot("Verify fetched clock-reserve scores and actual charged clocks"):
        check(*sys.argv[1:])
