"""Compare opening and later clocks within the same games, then attribute v7's long turns."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median, quantiles
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.collect_month import OUT as ARCHIVE
from benchmarks.greek_gift_model.prepare_defense import hash_file
from benchmarks.greek_gift_model.qualify_opening import OUT, compute_slot, read, save

BANDS = ((1, 5), (6, 10), (11, 20), (21, 30), (31, 40))
REPLAY = ROOT / "results/sketch5-v7-greek-attack-choices-2026-11-22-v1"
MATCH = ROOT / "results/sketch5-v6-tactical-sampler-200-2026-11-21-v1"


def clocks(game, side):
    assert game["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
    seat = int(side == "black")
    frames = game["frames"]
    rows = []
    for i in range(seat, len(frames) - 1, 2):
        before, after = frames[i:i+2]
        assert (before["ply"], after["ply"]) == (i, i+1)
        assert before["clocks"][1-seat] == after["clocks"][1-seat]
        elapsed = before["clocks"][seat] + 2 - after["clocks"][seat]
        assert elapsed >= -1e-5
        rows.append(dict(elapsed=max(0., elapsed), bank=before["clocks"][seat],
                         move=after["move"], ply=i))
    return rows


def phase_stats(games, keys, minimum_length=40):
    panel = [turns for turns in games if len(turns) >= minimum_length]
    out = {}
    for start, end in BANDS:
        if end > minimum_length:
            continue
        per_game = [turns[start-1:end] for turns in panel]
        all_rows = [row for chunk in per_game for row in chunk]
        div = {}
        for key in keys:
            values = [r[key] for r in all_rows]
            div[key] = dict(median=median(values), p90=quantiles(values, n=10, method="inclusive")[8],
                            under1=sum(v < 1 for v in values), over5=sum(v > 5 for v in values))
        out[f"{start}-{end}"] = div
    end_start, end = next(b for b in BANDS if b[1] == minimum_length)
    changes = {}
    for key in keys:
        delta = [median(r[key] for r in g[end_start-1:end]) - median(r[key] for r in g[:5]) for g in panel]
        changes[key] = dict(medianLateMinusOpening=median(delta), slowerLater=sum(d > 0 for d in delta),
                            fasterLater=sum(d < 0 for d in delta))
    return dict(games=len(panel), available=len(games), bands=out, withinGameChanges=changes)


def slow_turns(games):
    report = {}
    for start, end in (*BANDS, (41, 10**6), (1, 10**6)):
        selected = [r for turns in games for r in turns[start-1:end] if r["v7"] > 5]
        labeled = [r for r in selected if r.get("decisionSource") == "search"]
        report[f"{start}-{end}"] = dict(slow=len(selected), total=sum(len(g[start-1:end]) for g in games),
            sources=dict(Counter(r.get("decisionSource", "missing") for r in selected)), searched=len(labeled),
            beliefMajority=sum(r["beliefSeconds"] > r["v7"]/2 for r in labeled),
            beliefMedian=median(r["beliefSeconds"] for r in labeled) if labeled else None,
            constructionMedian=median(r["constructionSeconds"] for r in labeled) if labeled else None)
    return report


def main():
    refs = {r["id"]: r for r in read(ARCHIVE/"manifest.json")["games"]}
    meta = read(ARCHIVE/"selection.json")
    streams = read(OUT/"private-attack-choices-wire.json")
    public = {30: [], 33: []}
    matched = []
    for record in meta:
        gid = record["id"]
        side = "white" if record["white"] == "Greek Gift" else "black"
        version = record[side+"Version"]
        if version not in public:
            continue
        path = ROOT / refs[gid]["path"]
        assert hash_file(path) == refs[gid]["sha256"]
        game = read(path)
        assert game["id"] == gid and game[side] == "Greek Gift" and game[side+"Version"] == version
        rows = clocks(game, side)
        public[version].append(rows)
        if gid not in streams:
            continue
        stream = streams[gid]
        assert version == 30 and side == stream["side"]
        path = REPLAY/"histories"/gid
        answers = read(path/"accepted.json")
        native = [json.loads(line) for line in (path/"native.jsonl").read_text().splitlines()]
        annotated = []
        for turn, (r, wire, a, n) in enumerate(zip(rows, stream["turns"], answers, native, strict=True), 1):
            assert r["ply"] == wire["ply"] == a["ply"] and r["move"] == wire["committed"]
            assert abs(r["bank"]-wire["clock"]) < .0001 and abs(r["bank"]-n["bank"]) < .0001
            assert a["move"] == n["move"] and n["decision"] == turn
            annotated.append(dict(n, greek=r["elapsed"], v7=a["seconds"]))
        matched.append(annotated)
    assert len(matched) == len(streams) == 80
    own = []
    for spec in read(MATCH/"match-roster.json"):
        side = spec["color"]
        path = MATCH/"match"/spec["id"]
        receipt = read(path/"receipt.json")
        assert "FOW_TACTICAL32=tactical" in receipt["commands"][int(side=="black")]
        with gzip.open(path/"replay.json.gz", "rt") as f:
            rows = clocks(json.load(f), side)
        with gzip.open(path/(side+".jsonl.gz"), "rt") as f:
            native = [json.loads(line) for line in f]
        assert len(rows)-1 <= len(native) <= len(rows)
        annotated = []
        for turn, r in enumerate(rows, 1):
            n = native[turn-1] if turn <= len(native) else {}
            if n:
                assert r["move"] == n["move"] and n["decision"] == turn
                assert abs(r["bank"]-n["bank"]) < .0001
            annotated.append(dict(n, v7=r["elapsed"]))
        own.append(annotated)
    assert len(own) == 200
    datasets = dict(greekV30=(public[30], ["elapsed"]), greekV33=(public[33], ["elapsed"]),
                    sameHistory=(matched, ["greek", "v7"]), v7VsV6=(own, ["v7"]))
    out = dict(phases={k:{str(limit):phase_stats(games, keys, limit) for limit in (20, 40)}
                       for k, (games, keys) in datasets.items()},
               slowerThanFiveSeconds=dict(sameHistory=slow_turns(matched), v7VsV6=slow_turns(own)),
               method="Within each panel, retain games reaching the terminal band and pool their equal numbers of turns per band. Within-game changes compare each game's median in the terminal band with its median in turns 1–5. Long-turn attribution uses all accepted turns, labels only complete search rows and keeps missing or deadline rows in counts.")
    save(OUT/"phase-clock-profiles.json", out)
    late = {}
    for version, games in public.items():
        reaching_sixty = [g for g in games if len(g) >= 60]
        phases = {}
        for start, end in (*BANDS, (41, 50), (51, 60)):
            chunk = [r for g in reaching_sixty for r in g[start-1:end]]
            phases[f"{start}-{end}"] = dict(medianSeconds=median(r["elapsed"] for r in chunk),
                medianBankBeforeTurn=median(r["bank"] for r in chunk),
                subsecond=sum(r["elapsed"] < 1 for r in chunk), turns=len(chunk))
        late[str(version)] = dict(games=len(reaching_sixty), bands=phases)
    save(OUT/"phase-clock-long-games.json", late)
    for k, p in out["phases"].items():
        s = p["40"]
        print(k, s["games"], list((b, {key:round(stat["median"], 2) for key,stat in v.items()}) for b,v in s["bands"].items()), s["withinGameChanges"])
    for k, profile in out["slowerThanFiveSeconds"].items():
        print(k, profile["1-1000000"])


if __name__ == "__main__":
    with compute_slot("Compare Greek Gift's clock across phases with matched Fogitos v7 telemetry"):
        main()
