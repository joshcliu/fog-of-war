"""Check the round-number support threshold on archived versions outside discovery."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_opening_clocks.public_profile import native_library, compatible

STUDY = ROOT / "results/local-v7-greek-gift-opening-clocks-2026-11-21-v1"


def history(frame_list, turn):
    events = []
    for ply in range(2 * turn):
        events.append(frame_list[ply]["black"])
        if ply % 2 and ply < 2 * turn - 1:
            events.append(frame_list[ply+1]["move"])
    return tuple(events)


def run():
    protocol = json.loads((STUDY / "threshold-protocol.json").read_text())
    seen_histories = set()
    discovery_openings = set()
    rows = json.loads((STUDY / "observations.json").read_text())
    for r in rows:
        if "fifthCompatible" in r:
            game = json.loads((ROOT / r["file"]).read_bytes())
            frames = game["frames"]
            discovery_openings.add(tuple(f["move"] for f in frames[1:9]))
            seen_histories.add(history(frames, 5))

    detail = []
    cache = {}
    with tempfile.TemporaryDirectory() as tmp:
        lib = native_library(Path(tmp) / "support.so")
        for row in rows:
            if row["side"] != "black" or row["version"] not in [27, 28] or len(row["moves"]) < 5:
                continue
            g = json.loads((ROOT / row["file"]).read_text())
            fs = g["frames"]
            key = history(fs, 5)
            uci = tuple(f["move"] for f in fs[1:9])
            if key not in cache:
                cache[key] = compatible(lib, key)
            n = cache[key]
            t = row["moves"][4][1]
            label = "subsecond" if t < 1 else "long" if t > 7 else "ordinary"
            guess = None if n is None else ("long" if n > protocol["threshold"] else "ordinary")
            detail.append(dict(id=row["id"],version=row["version"],elapsed=t,states=n,observed=label,predicted=guess,
                newPrivate=key not in seen_histories,newOpening=uci not in discovery_openings,
                opening=" ".join(uci),history=hashlib.sha256("\n".join(key).encode()).hexdigest()))
    def report(xs):
        measured = [r for r in xs if r["observed"] != "subsecond" and r["predicted"] is not None]
        return dict(games=len(xs),subsecond=sum(r["observed"]=="subsecond" for r in xs),censored=sum(r["states"] is None for r in xs),
                    measured=len(measured),correct=sum(r["observed"]==r["predicted"] for r in measured),
                    confusion=Counter(r["observed"]+" predicted "+r["predicted"] for r in measured))
    novel = [r for r in detail if r["newPrivate"] and r["newOpening"]]
    by_key = {r["history"]:r for r in reversed(novel)}
    result = dict(full=report(detail), novel=report(novel), uniqueNovel=report(list(by_key.values())), observations=detail)
    with (STUDY / "threshold-check.json").open("x") as f:
        json.dump(result, f, indent=2);f.write("\n")
    print({k:v for k,v in result.items() if k!="observations"})


if __name__ == "__main__":
    with compute_slot("Check Greek Gift's timing threshold on unseen private openings"):
        run()
