"""Test exact private-history opponent forecasts against submitted Fogitos v6."""
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opponent_policy.build import build
from benchmarks.v6_opponent_policy.check import check
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_streamed_search import matches

ARMS = ("control", "opponent-policy")
COLORS = ("white", "black")


def play(plan, dest):
    spec = read(dest / "spec.json")
    enabled = spec["arm"] == "opponent-policy"

    def seated(protocol, role, seed, log):
        flag = int(enabled and role == "candidate")
        return ["env", f"FOW_EXACT_OPPONENT_POLICY={flag}", *command(protocol, role, seed, log)]

    with patch.object(matches, "command", seated):
        matches.play(plan, dest)
    score = read(dest / "score.json")
    receipt = read(dest / "receipt.json")
    assert receipt["clock"] == plan["clock" if spec["stage"] == "match" else "safetyClock"]
    for color, argv in zip(COLORS, receipt["commands"], strict=True):
        candidate = color == spec["color"]
        binary = ROOT / plan["output"] / "brain" if candidate else ROOT / plan["reserveBrain"]
        assert Path(argv[argv.index("--brain") + 1]) == binary
        assert int(argv[argv.index("--seed") + 1]) == spec[color + "Seed"]
        assert argv[argv.index("--rounds") + 1] == "0"
        assert f"FOW_EXACT_OPPONENT_POLICY={int(enabled and candidate)}" in argv
    path = dest / (spec["color"] + ".jsonl.gz")
    rows = []
    if path.exists():
        with gzip.open(path, "rt") as stream:
            rows = list(map(json.loads, stream))
    if not enabled:
        assert all("opponentPolicyBindings" not in r for r in rows)
    score["firstFourWithForecast"] = sum(r.get("opponentPolicyBindings", 0) > 0 for r in rows[:4])
    shared.save(dest / "score.json", score)


def stage(plan, protocol, name, lanes):
    out = ROOT / plan["output"]
    first = plan["firstSeed"] if name == "match" else plan["safetySeed"]
    count = plan["pairs"] if name == "match" else 4
    roster = fixtures(dict(plan, firstSeed=first, pairs=count, arms=ARMS))
    for spec in roster:
        spec.update(stage=name, workers=0)
    random.Random(first).shuffle(roster)
    shared.save(out / (name + "-fixtures.json"), roster)

    def worker(spec, lane):
        dest = out / name / spec["id"]
        dest.mkdir(parents=True)
        shared.save(dest / "spec.json", spec)
        result = shared.bounded.run_logged(
            [sys.executable, "-Bu", __file__, protocol, dest], dest / "worker", lane, timeout=3600)
        if result["returncode"]:
            raise RuntimeError((dest / "worker/stderr.txt").read_text()[-2000:])
        return dict(ok=True, row=read(dest / "score.json"))

    def closed(receipt):
        with (out / (name + "-closed.jsonl")).open("a") as stream:
            print(json.dumps(receipt), file=stream)

    finished = shared.schedule(roster, lanes, worker, closed)
    assert len(finished) == len(roster) and all(x["ok"] for x in finished)
    rows = [x["row"] for x in finished]
    assert {x["id"] for x in rows} == {x["id"] for x in roster}
    rates, panels = {}, {}
    for arm in ARMS:
        games = [x for x in rows if x["arm"] == arm]
        rates[arm] = [sum(x["points"] for x in games if x["seed"] == s) / 2
                      for s in range(first, first + count)]
        panels[arm] = dict(points=sum(x["points"] for x in games), games=len(games),
                           wdl=[sum(x["points"] == v for x in games) for v in (1, .5, 0)],
                           forfeits=sum(bool(x["forfeit"]) for x in games), score=interval(rates[arm]),
                           gamesWithForecast={c: sum(x["firstFourWithForecast"] > 0 for x in games
                                                     if x["color"] == c) for c in COLORS})
    difference = interval([a - b for a, b in zip(rates[ARMS[1]], rates[ARMS[0]], strict=True)])
    report = dict(panels=panels, pairedDifference=difference)
    shared.save(out / (name + "-summary.json"), report)
    return report


def verify(inputs):
    for name, digest in inputs.items():
        if shared.sha(ROOT / name) != digest:
            raise ValueError("Input mismatch: " + name)


def run(plan, protocol):
    assert state() == 1
    inputs = plan["hashes"] | plan["remoteHashes"]
    verify(inputs)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol, out / "protocol.json")
    build((ROOT / plan["reserveBrain"]).parent, ROOT / plan["table"], out)
    binary = out / "brain"
    digest = shared.sha(binary)
    shared.save(out / "build.json", dict(binary=digest, table=shared.sha(ROOT / plan["table"]),
                sources={p.name: shared.sha(p) for p in (out / "sources").iterdir()}))
    allocation = shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
    shared.save(out / "allocation.json", allocation)
    lanes = shared.bounded.LANES = allocation["lanes"]
    preflight = out / "qualification"
    preflight.mkdir()
    check_run = shared.bounded.run_logged([sys.executable, "-Bu", __file__, protocol, "qualify"],
                                          out / "qualification-worker", 0, timeout=600)
    if check_run["returncode"]:
        raise RuntimeError((out / "qualification-worker/stderr.txt").read_text()[-2000:])
    if not read(preflight / "qualification.json")["passed"]:
        shared.save(out / "result.json", dict(stopped="Linux fixed-work qualification"))
        return
    (out / "slots").mkdir()
    for n in range(6):
        (out / "slots" / str(n)).touch()
    for name in ("safety", "match"):
        report = stage(plan, protocol, name, lanes)
        verify(inputs)
        assert shared.sha(binary) == digest
        panels = report["panels"]
        clean = all(p["forfeits"] == 0 for p in panels.values())
        active = all(panels["opponent-policy"]["gamesWithForecast"].values())
        if name == "safety" and not (clean and active):
            shared.save(out / "result.json", dict(stopped="safety", **report))
            return
    shared.save(out / "result.json", dict(complete=True, metScoreTarget=panels["opponent-policy"]["points"] >= 37.5,
                                         clean=clean, **report))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    if len(sys.argv) == 2:
        with compute_slot(plan["id"]):
            run(plan, path)
    elif sys.argv[2] == "qualify":
        output = ROOT / plan["output"]
        check(ROOT / plan["reserveBrain"], output / "brain", ROOT / plan["stockfish"],
              plan["qualificationSeed"], output / "qualification")
    else:
        play(plan, Path(sys.argv[2]))
