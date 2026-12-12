"""Follow the next move after expensive belief work and recount both seats in arena games."""
from collections import defaultdict
from statistics import mean, median

from benchmarks.v7_opening_clocks.bank_reserve import archive
from benchmarks.v7_opening_clocks.phase_profile import (
    ARCHIVE, MATCH, OUT, ROOT, clocks, compute_slot, hash_file, read, save,
)


def next_move_cost(panel):
    """Compare next-turn delays within a game and ten-turn band, conditional on another turn."""
    groups = defaultdict(list)
    totals = defaultdict(list)
    unmeasured = 0
    for spec, turns in panel:
        for turn, (current, following) in enumerate(zip(turns, turns[1:]), 1):
            if turn <= 10:
                continue
            native = current["native"]
            if native.get("decisionSource") != "search":
                unmeasured += 1
                continue
            heavy = native["beliefSeconds"] > 2
            groups[spec["id"], (turn - 1) // 10, heavy].append(following["elapsed"] > 5)
            totals[heavy].append(following["elapsed"])
    by_game = defaultdict(list)
    for game, band, heavy in groups:
        if heavy and (game, band, False) in groups:
            by_game[game].append(mean(groups[game, band, True]) - mean(groups[game, band, False]))
    return dict(
        games=len(panel), missingPriorBreakdown=unmeasured,
        nextTurn={name:dict(decisions=len(totals[flag]), overFive=sum(t > 5 for t in totals[flag]),
                            medianSeconds=median(totals[flag]))
                  for flag, name in ((True, "afterOverTwoSecondsOfBelief"), (False, "afterAtMostTwo"))},
        matchedGames=len(by_game), matchedBands=sum(map(len, by_game.values())),
        matchedDifference=mean(mean(bands) for bands in by_game.values()) if by_game else None,
    )


def arena_games():
    refs = {row["id"]: row for row in read(ARCHIVE / "manifest.json")["games"]}
    result = {}
    for row in read(ARCHIVE / "selection.json"):
        side = "white" if row["white"] == "Fogitos" else "black"
        if row[side] != "Fogitos" or row[side + "Version"] != 6:
            continue
        ref = refs[row["id"]]
        path = ROOT / ref["path"]
        assert hash_file(path) == ref["sha256"]
        game = read(path)
        assert game["id"] == row["id"]
        seats = {}
        for color in ("white", "black"):
            assert (game[color], game[color + "Version"]) == (row[color], row[color + "Version"])
            turns = clocks(game, color)
            bands = {}
            for start, end in ((1, 5), (6, 10), (11, 20), (21, 30), (31, 40), (41, 50), (51, 60)):
                if len(turns) >= end:
                    elapsed = [turn["elapsed"] for turn in turns[start-1:end]]
                    bank_after = turns[end-1]["bank"] + 2 - elapsed[-1]
                    assert abs(bank_after - (180 + 2 * end - sum(t["elapsed"] for t in turns[:end]))) < 0.0001
                    bands[f"{start}-{end}"] = dict(medianSeconds=median(elapsed), bankAfter=bank_after)
            seats[game[color]] = dict(color=color, version=game[color + "Version"], turns=len(turns), bands=bands)
        result[game["id"]] = dict(seats=seats, source=ref["path"], sha256=ref["sha256"])
    return result


def main():
    panel = archive(MATCH, fixed_white=False)
    assert len(panel) == 200 and all(spec["arm"] == "tactical" for spec, _ in panel)
    timing = {}
    for parity, label in ((0, "evenSeeds"), (1, "oddSeeds")):
        split = [(spec, turns) for spec, turns in panel if spec["seed"] % 2 == parity]
        assert len(split) == 100
        timing[label] = next_move_cost(split)
    games = arena_games()
    save(OUT / "turn-sequences.json", dict(
        method="Observed clocks at 180+2. After own move ten, given a completed search and another accepted move, compare the probability its entire charge exceeds five seconds after more than two seconds of belief work versus at most two. A matched difference averages within-game, ten-move-band rate differences equally across eligible bands and then across games. This describes clock pressure on observed paths.",
        source=str(MATCH.relative_to(ROOT)), nextV7Move=timing, directArenaV6=games,
    ))
    print(timing)


if __name__ == "__main__":
    with compute_slot("Reconstruct paired arena clocks and consecutive Fogitos move costs"):
        main()
