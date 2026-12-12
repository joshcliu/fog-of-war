"""Verify every reported point, archive, cold-start slot, clock, and final disposition."""
import gzip
import json
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
import argparse

from review import ROOT, read, sha


JOB = "sketch5-v7-group-scheduler-admission-2026-11-23-v1"


def audit(job=JOB):
    folder = ROOT / "results" / job
    plan = read(folder / "protocol.json")
    assert plan == read(ROOT / "benchmarks/plans" / (job + ".json"))
    prior = ROOT / plan["previousStudy"]
    assert read(prior / "packages.json") == read(folder / "packages.json")
    assert sha(folder / "model.hpp") == sha(prior / "model.hpp")
    for package in read(folder / "packages.json").values():
        assert sha(folder / package["archive"]) == package["sha256"]
    assert sha(folder / "brain") == read(prior / "build.json")["brain"]
    state = read(folder / "result.json")
    stages = {}
    starts = []
    for stage in ("safety", "screen", "confirm", "field", "replication"):
        roster = folder / (stage + "-roster.json")
        if not roster.exists():
            continue
        rows = defaultdict(list)
        specs = read(roster)
        files = sorted((folder / stage).glob("*/audited.json"))
        ids = {s["id"]: s for s in specs}
        assert len(ids) == len(specs)
        for file in files:
            row = read(file)
            game = read(file.with_name("replay.json.gz"))
            assert all(row[k] == v for k, v in ids[row["id"]].items())
            side = row["color"]
            score = {"1-0": float(side == "white"), "0-1": float(side == "black"), "1/2-1/2": .5}[game["result"]]
            assert row["points"] == score and row["forfeit"] == game.get("failedSide")
            frames = game["frames"]
            assert row["plies"] == len(frames) - 1 and game["timeControl"]["incrementSeconds"] == 2
            trace = file.with_name(side + ".jsonl.gz")
            if trace.exists():
                with gzip.open(trace, "rt") as stream:
                    decisions = list(map(json.loads, stream))
                early = 0
                seat = int(side == "black")
                for d, fr in zip(decisions, frames[1+seat::2]):
                    assert d["move"] == fr["move"]
                    if d.get("groupPolicy"):
                        assert d["groupPreview"] >= 32 and d["decisionSource"] == "search"
                        early += 1
                    assert abs(d.get("bank", d.get("inputClockSeconds")) - frames[fr["ply"] - 1]["clocks"][seat]) < .0001
                assert early == row["early"]
            else:
                assert row["forfeit"]
            events = defaultdict(list)
            for line in file.with_name("startup.jsonl").read_text().splitlines():
                t = json.loads(line)
                events[t["pid"], t["label"]].append(t)
            for ev in events.values():
                assert [t["event"] for t in ev] == ["queued", "acquired", "released"]
                assert ev[1]["slot"] == ev[2]["slot"] == 0
                starts.append((ev[1]["at"], ev[2]["at"]))
            rows[row["opponent"], row["arm"]].append(row)
        full = folder / (stage + "-summary.json")
        metrics = read(full) if full.exists() else {}
        if metrics:
            assert len(files) == len(specs)
        cells = {}
        for (opponent, arm), games in rows.items():
            count = len(games)
            points = sum(r["points"] for r in games)
            failures = sum(bool(r["forfeit"]) for r in games)
            if metrics:
                entry = metrics[opponent][arm]
                assert count == entry["games"] and points == entry["points"] and failures == len(entry["forfeits"])
                assert all({r["color"] for r in games if r["seed"] == seed} == {"white", "black"} for seed in {r["seed"] for r in games})
            cells[opponent + "/" + arm] = dict(points=points, games=count, forfeits=failures,
                earlyTurns=sum(r["early"] for r in games), paired95=metrics.get(opponent, {}).get(arm, {}).get("pairedScore95"))
        stages[stage] = dict(scheduled=len(specs), audited=len(files), scores=cells)
    assert all(a[1] <= b[0] for a,b in pairwise(sorted(starts)))
    return dict(result=state["status"], qualified=state.get("qualified", False), stages=stages,
                sourcePackagesIdentical=True, verifiedNonoverlappingColdStarts=len(starts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--study", choices=[JOB, "sketch5-v7-group-scheduler-readiness-2026-11-23-v1"], default=JOB)
    job = parser.parse_args().study
    result = audit(job)
    name = job.removeprefix("sketch5-").replace("-2026-", "-audit-2026-")
    out = ROOT / "results" / ("local-" + name + ".json")
    content = json.dumps(result, indent=2) + "\n"
    if out.exists():
        assert out.read_text() == content
    else:
        out.write_text(content)
    print(content)
