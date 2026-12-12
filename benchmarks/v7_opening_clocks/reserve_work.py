"""Compare solver work before and at the first divergence in paired natural games."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save

DESIGN = Path(__file__).with_name("reserve_work_protocol.json")
METRICS = ("elapsed", "searchSeconds", "iterations", "expansions", "stockfishCalls")


def read_seat(folder, spec):
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        replay = json.load(stream)
    assert replay["id"] == spec["id"] and replay["timeControl"] == dict(baseSeconds=180, incrementSeconds=2)
    path = folder / (spec["color"] + ".jsonl.gz")
    if path.is_file():
        with gzip.open(path, "rt") as stream:
            rows = [json.loads(s) for s in stream]
    else:
        rows = []
    return replay["frames"], rows


def paired(key, tables, study):
    opponent, seed, side = key
    seat = int(side == "black")
    games = []
    for arm in ("off", "reserve-clock"):
        spec = tables[arm]
        folder = study / "match" / spec["id"]
        assert spec == read(folder / "spec.json") and spec["stage"] == "match"
        games.append(read_seat(folder, spec))
    assert all(tables["off"][s + "Seed"] == tables["reserve-clock"][s + "Seed"] for s in ("white", "black"))
    (off_frames, off_trace), (on_frames, on_trace) = games
    events = []
    for i in range(min(20, len(off_frames[seat+1::2]), len(on_frames[seat+1::2]))):
        ply = 2 * i + seat
        private = [f[side] for f in off_frames[:ply+1]] == [f[side] for f in on_frames[:ply+1]]
        physical = [f["move"] for f in off_frames[1:ply+1]] == [f["move"] for f in on_frames[1:ply+1]]
        if (i and not physical) or not private:
            break
        event = dict(turn=i + 1, physical=physical)
        if i >= min(len(off_trace), len(on_trace)):
            events.append(dict(event, status="missing row"))
            break
        rows = []
        for frames, traces in games:
            row = traces[i]
            before, after = frames[ply:ply+2]
            assert row["decision"] == i+1 and abs(before["clocks"][seat] - row["bank"]) < .0001
            assert row["move"] == after["move"] and before["clocks"][1-seat] == after["clocks"][1-seat]
            rows.append(dict(row, elapsed=before["clocks"][seat]+2-after["clocks"][seat]))
        a, b = rows
        if i == 0:
            assert a["bank"] == b["bank"] == 180
        if any(r["decisionSource"] != "search" for r in rows):
            events.append(dict(event, status="fallback", off=a["decisionSource"], reserve=b["decisionSource"]))
        else:
            if i == 0:
                assert a["positions"] == b["positions"]
            events.append(dict(event, status="compared", off=a["move"], reserve=b["move"], added=b["clockAdded"],
                sameBeliefCount=a["positions"] == b["positions"],
                offMassOnReserve=a["strategy"].get(b["move"], 0) if a.get("strategy") else None,
                offMetrics={k:a[k] for k in METRICS},
                reserveMetrics={k:b[k] for k in METRICS}, delta={k:b[k]-a[k] for k in METRICS}))
        if a["move"] != b["move"]:
            break
    return dict(opponent=opponent, seed=seed, side=side, events=events)


def summarize(cases):
    first = [c["events"][0] for c in cases if c["events"] and c["events"][0]["status"] == "compared"]
    reviewed = [[e for e in c["events"] if e["status"] == "compared" and e["physical"]] for c in cases]
    def typical(rows, field):
        return {k:median(r[field][k] for r in rows) for k in METRICS} if rows else {}
    switches = [e for e in first if e["off"] != e["reserve"]]
    return dict(seats=len(cases), firstCompared=len(first), firstSamePhysical=sum(e["physical"] for e in first),
                movesChanged=len(switches), changedFromZeroMass=sum(e["offMassOnReserve"]==0 for e in switches),
                added=median(e["added"] for e in first) if first else None, off=typical(first,"offMetrics"),
                reserve=typical(first,"reserveMetrics"), pairedDelta=typical(first,"delta"),
                secondaryMatchingTurns=dict(Counter(e["turn"] for rows in reviewed for e in rows)),
                secondaryMedianPerSeatDelta={k:median(median(e["delta"][k] for e in rows) for rows in reviewed if rows)
                                           for k in METRICS} if any(reviewed) else {})


def main():
    study = ROOT / "results" / read(DESIGN)["study"]
    feed = (study / "match-closed.jsonl").read_bytes()
    closed = [json.loads(s) for s in feed.splitlines()]
    cells = defaultdict(dict)
    for entry in closed:
        if entry["ok"]:
            row = entry["row"]
            folder = study / "match" / row["id"]
            assert row == read(folder / "audited.json")
            spec = read(folder / "spec.json")
            cell = cells[spec["opponent"], spec["seed"], spec["color"]]
            assert spec["arm"] not in cell
            cell[spec["arm"]] = spec
    cases = [paired(k, v, study) for k, v in sorted(cells.items()) if len(v)==2]
    result = {s:summarize([c for c in cases if c["side"]==s]) for s in ("white","black")}
    digest = sha256(feed).hexdigest()
    save(study/f"search-work-at-{len(closed)}-{digest[:8]}.json",
         dict(registered=hash_file(DESIGN), closed=len(closed), closedHash=digest, errors=sum(not r["ok"] for r in closed),
              unmatched=sum(len(v) for v in cells.values() if len(v)<2), bySide=result, cases=cases))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with compute_slot("Audit additional clock and actual search work in matched Fogitos seats"):
        main()
