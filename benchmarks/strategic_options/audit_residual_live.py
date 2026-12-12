"""Check the frozen guard decision and the subsequent private-search decision independently."""
from collections import Counter
from math import isfinite
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_early_guard.strength_audit import audit_candidate
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_v1_opponents import match as protocol
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_validation import audit as validation
from benchmarks.strategic_options.residual_live_check import activation
from benchmarks.submission_composition.study import read, sha

SOURCE = ROOT / "results/sketch5-residual-live-contract-2026-11-17-v3"
OUTPUT = ROOT / "results/local-residual-live-stage-audit-2026-11-17-v1"


def native_decision(row):
    extension = row.get("residualSearch")
    if extension is None or extension["source"] == "native":
        return row
    assert extension["source"] in {"checked 32", "checked 128"}
    assert row["error"] is None and row["source"] in {"search", "search_checkpoint"}
    guard = row["kingGuard"]
    native, alternate = extension["actions"]
    assert native == guard["output"] and guard["completed"] and guard["worlds"] > 0
    assert (guard["endpoint"], guard["digest"]) == (row["ply"], row["digest"])
    counts = guard["counts"]
    assert counts[native][0] == guard["worlds"]
    alternatives = []
    for move, (seen, danger) in counts.items():
        value = guard["values"].get(move)
        if move != native and seen == guard["worlds"] and danger <= counts[native][1] and value is not None and isfinite(value):
            alternatives.append((-value, move))
    assert min(alternatives)[1] == alternate
    assert extension["extraWorlds"] == 96 and len(set(row["roots"])) == 32 and row["currentWorlds"] >= 128
    stages = extension["stages"]
    assert [s["n"] for s in stages] == ([32] if extension["source"] == "checked 32" else [32, 128])
    elapsed = 0.
    for stage in stages:
        a, b = stage["values"]
        assert isfinite(a) and isfinite(b) and stage["choice"] == int(b - a >= .03)
        assert elapsed <= stage["seconds"] <= extension["headroomAtStart"] - .05
        elapsed = stage["seconds"]
    assert row["move"] == extension["move"] == extension["actions"][stages[-1]["choice"]]
    return dict(row, move=native)


def audit():
    plan = read(SOURCE / "protocol.json")
    qualification = read(SOURCE / "qualification.json")
    assert sha(SOURCE / "fogitos-32-plus-96-private-search-rc1.zip") == qualification["archive"]
    roster = read(SOURCE / "roster.json")["bots"]
    results = []
    for game in plan["games"]:
        folder = SOURCE / "checked" / game["id"] / "game"
        files = ["candidate.jsonl", "opponent.jsonl", "summary.json", "replay.json",
                 "candidate.launch.json", "opponent.launch.json", "isolation.json"]
        pins = {name: sha(folder / name) for name in files}
        summary = read(folder / "summary.json")
        replay = read(folder / "replay.json")
        groups = [[json.loads(line) for line in (folder / name).read_text().splitlines()] for name in files[:2]]
        assert sum(map(len, groups)) == summary["plies"]
        scans = []
        for rows, arm, label in zip(groups, ("checked", "release"), ("candidate", "opponent")):
            launch = read(folder / (label + ".launch.json"))
            assert launch["isolated"] and not launch["globalSitePackages"] and launch["candidate"] == plan["labels"][arm]
            for row in rows:
                assert row["arenaLogging"]["droppedRecords"] == 0 and row["arenaLogging"]["seconds"] < .05
            scans.append(activation(rows, arm))
        windows = [(r["ply"] - 16) // 10 for r in groups[0] if r["residualSearch"]["source"].startswith("checked ")]
        assert len(set(windows)) == len(windows) and all(0 <= w < 8 for w in windows)
        # The wire, actual moves, actual history, opponent and final clock still reach the original auditors.
        # Only checks of v5's internal decision receive the saved pre-extension choice.
        with patch.object(protocol, "audit_decision", lambda r, *args: audit_decision(native_decision(r), *args)), \
             patch.object(validation, "audit_candidate", lambda r, *args: audit_candidate(native_decision(r), *args)):
            audited_result(replay, groups, summary, [roster["candidate"], roster["frozen"]], plan["clocks"][game["stage"]])
        audit_startup(replay)
        frozen = [r for r in read(folder / "isolation.json") if r["operation"] == "freeze"]
        assert frozen and all(r["sampledRssBytes"] < plan["resources"]["rssGateGiB"] * 1024**3 for r in frozen)
        assert all(all("T" in p["state"] or "Z" in p["state"] for p in r["processes"]) for r in frozen)
        assert all(sha(folder / name) == digest for name, digest in pins.items())
        results.append(dict(id=game["id"], stage=game["stage"], color=game["color"], points=summary["score"],
                            plies=summary["plies"], reason=summary["reason"], moves=scans[0], files=pins))
    stages = {}
    for stage in plan["clocks"]:
        games = [g for g in results if g["stage"] == stage]
        counts = Counter()
        for g in games:
            counts.update(g["moves"])
        stages[stage] = dict(points=sum(g["points"] for g in games), games=len(games), moves=dict(counts))
    receipt = dict(archive=qualification["archive"], sourceProtocol=sha(SOURCE / "protocol.json"),
                   originalFailure=sha(SOURCE / "failure.json"), games=results, stages=stages,
                   engineeringOnly=True, scope="Independent postgame audit on the original unchanged games")
    OUTPUT.mkdir(exist_ok=False)
    (OUTPUT / "review.json").write_text(json.dumps(receipt,indent=2) + "\n")
    print(json.dumps(stages))


if __name__ == "__main__":
    with compute_slot("audit both decision stages on the existing four tournament games"):
        audit()
