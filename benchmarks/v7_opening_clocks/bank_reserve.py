"""Fit an empirical clock reserve, then replay a private spending policy with frozen costs."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
from statistics import median

PLAN = Path(__file__).with_name("bank_reserve_protocol.json")


def key(turn, count):
    phase = "early" if turn <= 10 else "middle" if turn <= 25 else "late"
    size = "small" if count < 4096 else "medium" if count < 65536 else "large"
    return phase, phase + "-" + size


def archive(path, fixed_white):
    from benchmarks.v7_opening_clocks.phase_profile import clocks, read
    panel = []
    roster = read(path / "match-roster.json")
    for spec in roster:
        folder = path / "match" / spec["id"]
        side = "white" if fixed_white else spec["color"]
        with gzip.open(folder / "replay.json.gz", "rt") as stream:
            game = json.load(stream)
        assert not game.get("failedSide") and game["id"] == spec["id"]
        with gzip.open(folder / (side + ".jsonl.gz"), "rt") as stream:
            native = [json.loads(line) for line in stream]
        turns = clocks(game, side)
        assert len(turns) - 1 <= len(native) <= len(turns)
        for i, t in enumerate(turns):
            n = native[i] if i < len(native) else {}
            if n:
                assert n["move"] == t["move"] and n["decision"] == i + 1
                assert abs(n["bank"] - t["bank"]) < .0001
                if n["decisionSource"] == "search":
                    assert n["tacticalEnabled"] and n["positions"] > 0
            t["native"] = n
        panel.append((spec, turns))
    return panel


def fit(panel):
    samples = defaultdict(list)
    for _, turns in panel:
        required_next = 0.
        maxima = {}
        for i in reversed(range(len(turns))):
            row = turns[i]
            reserved = max(0., required_next - 2.)
            n = row["native"]
            if n.get("decisionSource") == "search":
                for group in ("all", *key(i + 1, n["positions"])):
                    maxima[group] = max(maxima.get(group, 0.), reserved)
            required_next = row["elapsed"] + reserved
        for group, peak in maxima.items():
            samples[group].append(peak)
    return {group:dict(games=len(v), reserve=max(24., 2. + sorted(v)[math.ceil(.95 * len(v)) - 1]))
            for group, v in sorted(samples.items())}


def extra_charge(turn, bank, n, table, mode):
    if mode == "off" or n.get("decisionSource") != "search":
        return 0.
    phase, cell = key(turn, n["positions"])
    estimate = table["all"]
    if mode == "by-state":
        for group in (cell, phase):
            if table.get(group, {}).get("games", 0) >= 20:
                estimate = table[group]
                break
    reserve = estimate["reserve"]
    if bank <= reserve:
        return 0.
    prep = n["beliefSeconds"] + n["constructionSeconds"] + .25
    ordinary = min(1., max(.01, (bank - n["beliefSeconds"] - .5) / 2))
    ordinary = max(.001, ordinary - n["samplerSeconds"])
    base = prep + 1.1 * ordinary
    target = min(7., 2. + (bank - reserve) / 24.)
    return max(0., min(target - base, bank - reserve - base))


def trace(spec, turns, table, mode):
    bank, extra = 180., 0.
    baseline_margins = Counter()
    lowest = bank
    by_band = Counter()
    event = None
    for i, row in enumerate(turns, 1):
        actual, elapsed, n = row["bank"], row["elapsed"], row["native"]
        assert abs(bank - (actual - extra)) < .0001
        old_deadline = actual - min(2., actual * .25)
        hard = bank - min(2., bank * .25)
        added = extra_charge(i, bank, n, table, mode)
        source = n.get("decisionSource", "missing")
        if elapsed > old_deadline:
            baseline_margins[source] += 1
        if extra + added > 0 and elapsed + added > hard and hard - added < old_deadline:
            event = dict(turn=i, bank=bank, baselineBank=actual, baselineSeconds=elapsed,
                         proposedExtra=added, source=source, baselineOverMargin=elapsed > old_deadline)
            break
        bank += 2. - elapsed - added
        lowest = min(lowest, bank)
        extra += added
        by_band["1-10" if i <= 10 else "11-25" if i <= 25 else "26+"] += added
    return dict(id=spec["id"], seed=spec["seed"], totalAdded=extra, addedByPhase=dict(by_band),
                lowestCompletedBank=lowest, firstCrossing=event, baselineMargins=dict(baseline_margins))


def summary(rows):
    crossings = [r["firstCrossing"] for r in rows if r["firstCrossing"]]
    new = [x for x in crossings if x["source"] == "search" and not x["baselineOverMargin"]]
    return dict(games=len(rows), newInterruptedGames=len(new), anyCrossing=len(crossings),
                sourcesAtCrossing=dict(Counter(x["source"] for x in crossings)),
                extraSecondsMedian=median(r["totalAdded"] for r in rows),
                medianLowestBank=median(r["lowestCompletedBank"] for r in rows),
                nativeOverMargin=dict(sum((Counter(r["baselineMargins"]) for r in rows), Counter())))


def main():
    from benchmarks.v7_opening_clocks.phase_profile import ROOT, hash_file, read, save
    p = read(PLAN)
    own = archive(ROOT / p["source"], False)
    external = archive(ROOT / p["externalSource"], True)
    calibration = [g for g in own if g[0]["seed"] % 2 == 0]
    held = [g for g in own if g[0]["seed"] % 2 == 1]
    for group in (calibration, held):
        assert len(group) == 100 and len({s["seed"] for s, _ in group}) == 50
        assert all(count == 1 for count in Counter((s["seed"], s["color"]) for s, _ in group).values())
    sets = {"held-v6":held, **{"external-" + opp:[g for g in external if g[0]["opponent"] == opp]
                              for opp in ("v4", "v7")}}
    table = fit(calibration)
    examples = {}
    scores = {}
    for tag, group in sets.items():
        assert len(group) == (100 if tag == "held-v6" else 48)
        examples[tag], scores[tag] = {}, {}
        for mode in ("off", "global", "by-state"):
            rows = [trace(spec, turns, table, mode) for spec, turns in group]
            examples[tag][mode] = rows
            scores[tag][mode] = summary(rows)
    passed = all(v["by-state"]["newInterruptedGames"] / v["by-state"]["games"] <= .05
                 and v["by-state"]["extraSecondsMedian"] >= 20 for v in scores.values())
    dest = ROOT / "results" / p["id"]
    dest.mkdir(exist_ok=True)
    save(dest / "replay-paths.json", examples)
    save(dest / "result.json", dict(designSha256=hash_file(PLAN), calibration=table, panels=scores, advance=passed,
                                   pathsSha256=hash_file(dest / "replay-paths.json")))
    print(json.dumps(dict(advance=passed, panels=scores), indent=2))


if __name__ == "__main__":
    from benchmarks.compute_slot import compute_slot
    with compute_slot("Replay v7 with reserves fitted on separate opening seeds"):
        main()
