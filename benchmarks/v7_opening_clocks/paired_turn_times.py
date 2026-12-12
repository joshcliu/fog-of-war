"""Compare the two measured move times on each matched v30 private history."""
import json
from statistics import median

from benchmarks.v7_opening_clocks.phase_profile import (
    ARCHIVE, BANDS, OUT, REPLAY, ROOT, clocks, compute_slot, hash_file, read, save,
)


def main():
    references = {row["id"]: row for row in read(ARCHIVE / "manifest.json")["games"]}
    streams = read(OUT / "private-attack-choices-wire.json")
    panels = {band: [] for band in BANDS}
    for game_id, stream in streams.items():
        side = stream["side"]
        ref = references[game_id]
        path = ROOT / ref["path"]
        assert hash_file(path) == ref["sha256"]
        game = read(path)
        assert (game["id"], game[side], game[side + "Version"]) == (game_id, "Greek Gift", 30)
        folder = REPLAY / "histories" / game_id
        v7 = read(folder / "accepted.json")
        trace = [json.loads(line) for line in (folder / "native.jsonl").read_text().splitlines()]
        turns = list(zip(clocks(game, side), stream["turns"], v7, trace, strict=True))
        if len(turns) < 40:
            continue
        for start, end in BANDS:
            for turn, (greek, private, answer, native) in enumerate(turns[start-1:end], start):
                assert greek["ply"] == private["ply"] == answer["ply"]
                assert greek["move"] == private["committed"] and answer["move"] == native["move"]
                assert abs(greek["bank"] - native["bank"]) < 0.0001 and native["decision"] == turn
                panels[start, end].append((game_id, greek["elapsed"], answer["seconds"], native))

    output = {}
    for (start, end), rows in panels.items():
        games = len({row[0] for row in rows})
        assert games == 45 and len(rows) == (end - start + 1) * games
        slower = [row for row in rows if row[2] > row[1]]
        measured = [row for row in slower if row[3]["decisionSource"] == "search"]
        output[f"{start}-{end}"] = dict(
            games=games, turns=len(rows), v7Slower=len(slower),
            medianGreekSeconds=median(row[1] for row in rows),
            medianV7Seconds=median(row[2] for row in rows),
            medianPairedGreekMinusV7=median(row[1] - row[2] for row in rows),
            v7SlowerWithCompletedSearch=len(measured),
            v7SlowerWithMajorityBelief=sum(row[3]["beliefSeconds"] > row[2] / 2 for row in measured),
        )
    save(OUT / "paired-turn-times.json", dict(
        bands=output,
        method="All 45 of the 80 sampled v30 games reaching own move 40. Compare the arena charge with the Sketch5 v7 wall time on each identical private history and bank. Include emergency decisions in the paired time counts. Attribute belief seconds only on completed searches. Hardware and playing environments differ.",
    ))
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    with compute_slot("Compare move times on identical Greek Gift and Fogitos histories"):
        main()
