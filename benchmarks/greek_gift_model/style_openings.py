"""Compare clocks on common opening decisions in real v30 games and v7 replays."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, compute_slot, read, save
from benchmarks.public_policy.private_stream import export_actor


def profile():
    sources = defaultdict(lambda: defaultdict(list))
    meta = {r["id"]: r for r in read(DATA/"selection.json")}
    native_dir = ROOT/"results/sketch5-v7-greek-private-defense-2026-11-22-v1"
    assert read(native_dir/"result.json")["returned"] == 80
    for entry in read(DATA/"manifest.json")["games"]:
        record = meta[entry["id"]]
        greek = "white" if record["white"] == "Greek Gift" else "black"
        if record[greek + "Version"] != 30:
            continue
        game = read(ROOT/entry["path"])
        frames = game["frames"]
        trace = native_dir/"histories"/game["id"]/"accepted.json"
        for index, side in enumerate(("white", "black")):
            native = read(trace) if trace.exists() and side != greek else []
            history = sha256(side.encode())
            arm = "greek" if side == greek else "field"
            for turn, row in enumerate(export_actor(game, side, stop_ply=12)[:6], 1):
                f = row["features"]
                ply = f["ply"]
                for value in (f["lastOwnMove"] or "_", f["previousView"], f["view"]):
                    history.update((value or "_").encode() + b"|")
                key = (side, turn, history.hexdigest(), int(f["clock"]//10))
                seconds = frames[ply]["clocks"][index] + 2 - frames[ply+1]["clocks"][index]
                assert abs(f["clock"]-frames[ply]["clocks"][index]) < .0001 and seconds >= -.001
                sources[arm][key].append((seconds, row["target"], game[side]))
                if native:
                    obs = native[turn-1]
                    assert obs["ply"] == ply and obs["move"] in f["legal"]
                    sources["v7"][key].append((obs["seconds"], obs["move"], "Fogitos"))
    common = set.intersection(*(set(cells) for cells in sources.values()))
    report = {}
    for side in ("white", "black"):
        for turns, label in (([1], "first"), (range(2,7), "twoToSix")):
            keys = sorted(k for k in common if k[0] == side and k[1] in turns)
            values = {}
            for arm, cells in sources.items():
                # One vote per shared history/bank cell. Each field team has one vote within a cell.
                medians = []
                for key in keys:
                    teams = defaultdict(list)
                    for seconds, _, team in cells[key]:
                        teams[team].append(seconds)
                    medians.append(statistics.median(statistics.median(v) for v in teams.values()))
                rows = [r for key in keys for r in cells[key]]
                values[arm] = dict(decisions=len(rows), teams=len({r[2] for r in rows}),
                                   medianCellSeconds=statistics.median(medians) if medians else None,
                                   mostCommonMoves=Counter(r[1] for r in rows).most_common(3))
            report[side+"-"+label] = dict(commonCells=len(keys), sources=values)
    result = dict(groups=report, definition="Exact own move and board-view history, same color and turn, 10-second bank band. Common cells weighted equally. Field team medians weighted equally within each cell. Greek Gift and field are measured on the arena. V7 timings are from the native private-history replay on Sketch5 with historical clocks.")
    save(OUT/"matched-opening-style.json", result)
    print(json.dumps(report))


if __name__ == "__main__":
    with compute_slot("Compare public players and v7 on the same private opening histories"):
        profile()
