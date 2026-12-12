"""Measure White sighting on the 256-root two-second candidate."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_color_width import study as parent
from benchmarks.v8_wide_white_sighting.build import build

wide, field, grid = parent.wide, parent.field, parent.grid
POLICIES = ("wide", "sighting")


def roster(plan):
    matches = []
    for row in field.fixture(plan, "match"):
        if row["color"] == "white" and row["arm"] == "challenger":
            for policy in POLICIES:
                matches.append(dict(row, mode="wide2", policy=policy,
                                    id=row["id"].replace("challenger", policy)))
    return matches


def command(plan, spec, side, out, dest):
    if side != spec["color"]:
        return grid.original_command(plan, spec, side, out, dest)
    route = "sighting-player" if spec["policy"] == "sighting" else "color-brain"
    return [*field.jobs.actor(plan, dest/(side+".jsonl"), spec[side+"Seed"], out/route), "--laboratory"]


def probe(plan, dest, spec):
    previous = parent.probe(plan, dest, spec)
    side = previous["seat"]
    trial = dict(color=side, policy="sighting", **{side+"Seed": spec["seed"]})
    evidence = {}
    for rounds in ([8, 0] if side == "white" else [8]):
        folder = dest / ("fixed-sighting" if rounds else "timed-sighting")
        folder.mkdir()
        args = command(plan, trial, side, ROOT/plan["output"], folder)
        args[args.index("--rounds")+1] = str(rounds)
        field.jobs.short_trial(plan, folder, args, spec["white"], None, 1)
        turn = field.read(folder/(side+".jsonl"))
        assert turn["decisionSource"] == "search"
        wide.search_counts(turn, 256, 0 if spec["white"] else 128, 2)
        assert ("sightCalls" in turn) == spec["white"]
        if rounds:
            same = previous["directAndRouted"][1]
            assert {k:turn[k] for k in same} == same
            assert not turn.get("sightCalls", 0)
        else:
            assert turn["growthGrant"] > 0 and turn["sightCalls"] > 0
        evidence[str(rounds)] = {k:turn[k] for k in ("rootTarget", "extraRootBudget", "growthGrant",
            "iterations", "expansions", "sightCalls", "sightDirected", "move") if k in turn}
    return dict(previous, sightingEvidence=evidence)


def play(plan, dest):
    with patch.object(wide, "command", command):
        wide.game(plan, dest)
    row = field.read(dest/"audited.json")
    log = dest/"white.jsonl.gz"
    evidence = Counter()
    if log.exists():
        with gzip.open(log, "rt") as stream:
            for turn in map(json.loads, stream):
                if turn["decisionSource"] != "search":
                    continue
                assert ("sightCalls" in turn) == (row["policy"] == "sighting")
                assert "refinePasses" not in turn
                evidence["directedTurns"] += int(turn.get("sightDirected", 0) > 0)
                for key in ("sightCalls", "sightPairs", "sightProbes", "sightDirected", "sightSeconds"):
                    evidence[key] += turn.get(key, 0)
    else:
        assert row["forfeit"]
    row["sighting"] = dict(evidence)
    field.save(dest/"audited.json", row)


def summarize(plan, specs, rows):
    expected = {s["id"]:s for s in specs}
    assert len(expected) == len({r["id"] for r in rows}) == len(rows) == 400
    assert all(all(r[k] == v for k,v in expected[r["id"]].items()) for r in rows)
    by_start = {"natural": [], "prescribed": []}
    indexed = {(r["seed"], r["policy"]):r for r in rows}
    for seed in sorted({r["seed"] for r in rows}):
        a,b = (indexed[seed,m] for m in POLICIES)
        for key in ("opening","color","opponent","whiteSeed","blackSeed"):
            assert a[key] == b[key]
        assert a["color"] == "white" and a["opponent"] == "v7"
        by_start["prescribed" if a["opening"] else "natural"].append((a["points"],b["points"]))
    assert all(len(pairs)==100 for pairs in by_start.values())
    def report(strata):
        rng = random.Random(plan["bootstrapSeed"])
        diffs = [[b-a for a,b in pairs] for pairs in strata]
        n = sum(map(len, strata))
        samples = sorted(sum(sum(rng.choices(d,k=len(d))) for d in diffs)/n for _ in range(20000))
        return dict(pairs=n, wide=sum(a for pairs in strata for a,b in pairs),
                    sighting=sum(b for pairs in strata for a,b in pairs),
                    change=sum(map(sum,diffs))/n, paired95=[samples[499],samples[19499]])
    split = {k:report([v]) for k,v in by_start.items()}
    main = report(list(by_start.values()))
    work = {}
    forfeits = []
    for mode in POLICIES:
        totals = Counter()
        for r in rows:
            if r["policy"] != mode:
                continue
            totals.update(r["usage"])
            totals.update(r["sighting"])
            totals["fallbackTurns"] += r["seats"].get("white",{}).get("fallbackTurns",0)
            if r["forfeit"]:
                forfeits.append(dict(id=r["id"], side=r["forfeit"], reason=r["reason"]))
        work[mode] = dict(totals)
    used = work["sighting"].get("directedTurns",0)>0 and all(work[m].get("extraWindowNodes",0)>0 for m in POLICIES)
    passed = main["sighting"]>=120 and main["paired95"][0]>0 and split["natural"]["change"]>0 and used and not forfeits
    return dict(overall=main, byStart=split, work=work, forfeits=forfeits,
                realizedTreatment=bool(used), qualifiesForBalancedTest=bool(passed))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv) == 2:
            with (field.bank.compute_slot(plan["id"]), patch.object(field.jobs,"probe",probe),
                  patch.multiple(grid, build=build, roster=roster, summarize=summarize, __file__=__file__)):
                grid.run(plan,path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            failures = ROOT/plan["output"]/"startup-failures"
            if len(list(failures.iterdir())) >= plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures; stop new admissions")
            play(plan,Path(sys.argv[2]))
