"""Reconstruct charged move times and opening support from cached public games."""
from collections import Counter, defaultdict
import ctypes
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

SIDE = ("white", "black")
TEAM = "Greek Gift"
CAPACITY = 1_000_000


def native_library(path):
    subprocess.run(["c++", "-std=c++17", "-O3", "-shared", "-fPIC",
                    str(ROOT / "native/belief.cpp"), "-o", str(path)], check=True)
    lib = ctypes.CDLL(str(path))
    ptr = ctypes.c_void_p
    size = ctypes.c_size_t
    string = ctypes.c_char_p
    for name, result, args in (("new", ptr, [ctypes.c_int, size]), ("delete", None, [ptr]),
                               ("move", ctypes.c_int, [ptr, string]), ("observe", ctypes.c_int, [ptr, string, ctypes.c_double]),
                               ("count", size, [ptr]), ("error", string, [ptr])):
        fn = getattr(lib, "fb_" + name)
        fn.argtypes, fn.restype = args, result
    return lib


def compatible(lib, events):
    pool = lib.fb_new(0, CAPACITY)
    assert pool
    try:
        for event in events:
            arg = event.encode()
            code = lib.fb_observe(pool, arg, 0.0) if len(event) == 64 else lib.fb_move(pool, arg)
            if code:
                error = lib.fb_error(pool).decode()
                if error == "capacity":
                    return None
                raise RuntimeError(error)
        return lib.fb_count(pool)
    finally:
        lib.fb_delete(pool)


def public_games():
    seen = set()
    for path in sorted((ROOT / "data").glob("public-top20*/replays/*.json")):
        if path.stem in seen:
            continue
        seen.add(path.stem)
        game = json.loads(path.read_bytes())
        if TEAM not in (game["white"], game["black"]):
            continue
        assert game["id"] == path.stem and game["timeControl"] == {"baseSeconds":180,"incrementSeconds":2}
        seat = int(game["black"] == TEAM)
        side = SIDE[seat]
        frames = game["frames"]
        moves = []
        events = []
        fifth_history = None
        for i, (before, after) in enumerate(zip(frames, frames[1:])):
            assert (before["ply"], after["ply"]) == (i, i+1)
            events.append(before[side])
            if i % 2 != seat:
                continue
            if len(moves) == 4:
                fifth_history = tuple(events)
            used = before["clocks"][seat] + 2 - after["clocks"][seat]
            assert used >= -0.00001
            moves.append((after["move"], round(used, 6)))
            events.append(after["move"])
        if moves:
            yield path, game[side + "Version"], side, moves, fifth_history


def run():
    observations = []
    cells = defaultdict(list)
    counts = {}
    with tempfile.TemporaryDirectory() as tmp:
        lib = native_library(Path(tmp)/"support.so")
        for path, version, side, moves, history in public_games():
            row = dict(id=path.stem, version=version, side=side, moves=moves,
                       file=str(path.relative_to(ROOT)))
            if (version, side) == (30, "black") and history is not None:
                if history not in counts:
                    counts[history] = compatible(lib, history)
                row["fifthCompatible"] = counts[history]
                row["historySHA256"] = hashlib.sha256("\n".join(history).encode()).hexdigest()
            observations.append(row)
            cells[version, side].append(row)
    summary = {}
    for (version, side), rows in sorted(cells.items()):
        turns = {}
        for t in (1,2,3,4,5,6,8,10,15,20,30,40,50):
            values = [r["moves"][t-1][1] for r in rows if len(r["moves"]) >= t]
            if values:
                turns[t] = dict(n=len(values), median=median(values), min=min(values), max=max(values))
        summary[f"v{version}-{side}"] = dict(games=len(rows),turns=turns,
            firstMoves=Counter(r["moves"][0][0] for r in rows),
            subsecondInFirstTen=sum(any(dt < 1 for _,dt in r["moves"][:10]) for r in rows))
    bands = defaultdict(list)
    for r in observations:
        if "fifthCompatible" in r:
            dt = r["moves"][4][1]
            bands["subsecond" if dt < 1 else "1to7" if dt <= 7 else "over7"].append(r)
    support = {}
    for band, rows in bands.items():
        exact = [r["fifthCompatible"] for r in rows if r["fifthCompatible"] is not None]
        support[band] = dict(games=len(rows), uniqueHistories=len({r["historySHA256"] for r in rows}),
            censoredAtCapacity=len(rows)-len(exact), medianUncensored=median(exact) if exact else None,
            minUncensored=min(exact) if exact else None,maxUncensored=max(exact) if exact else None)
    out = ROOT / "results/local-v7-greek-gift-opening-clocks-2026-11-21-v1"
    out.mkdir(exist_ok=False)
    for name, data in (("observations",observations),("summary",dict(cells=summary,fifthSupport=support,
                  capacity=CAPACITY, games=len(observations),privateHistoryCount=len(counts)))):
        (out / (name + ".json")).write_text(json.dumps(data,indent=2)+"\n")
    print(len(observations), support, flush=True)


if __name__ == "__main__":
    with compute_slot("Profile archived Greek Gift clocks and fifth-turn private support"):
        run()
