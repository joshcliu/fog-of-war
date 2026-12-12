"""Compare two simple explanations for Greek Gift's fast late turns in cached replays."""
from collections import defaultdict
import gzip
import json
from statistics import mean, median

from benchmarks.v7_opening_clocks.phase_profile import ARCHIVE, MATCH, OUT, ROOT, clocks, compute_slot, hash_file, read, save


def main():
    manifest = {r["id"]: r for r in read(ARCHIVE / "manifest.json")["games"]}
    games = {30: {}, 33: {}}
    opposing = defaultdict(list)
    for meta in read(ARCHIVE / "selection.json"):
        side = "white" if meta["white"] == "Greek Gift" else "black"
        version = meta[side + "Version"]
        if version not in games:
            continue
        source = manifest[meta["id"]]
        path = ROOT / source["path"]
        assert hash_file(path) == source["sha256"]
        game = read(path)
        assert game[side] == "Greek Gift" and game[side + "Version"] == version
        games[version][meta["id"]] = (side, clocks(game, side))
        opposite = "black" if side == "white" else "white"
        errors = [abs(r["elapsed"] - r["bank"] / 6) for r in clocks(game, opposite)[30:]
                  if r["bank"] < 16]
        if errors:
            opposing[game[opposite]].append(errors)

    # Previously published phase medians imply ~1/6 at low clocks in both versions.
    # Fix the formula here and check each move; it is an exploratory reconstruction.
    by_turn = defaultdict(list)
    for side, rows in games[30].values():
        for turn, row in enumerate(rows, 1):
            by_turn[side, turn].append(row["elapsed"])
    reports = {}
    for version, panel in games.items():
        turns = {}
        for low, high in ((0, 16), (16, 24), (24, 40)):
            by_game = {}
            for gid, (side, rows) in panel.items():
                errors = []
                for turn, row in enumerate(rows, 1):
                    if turn < 31 or not low <= row["bank"] < high:
                        continue
                    t = row["elapsed"]
                    history = by_turn.get((side, turn), [])
                    errors.append((abs(t - row["bank"] / 6), abs(t - 2),
                                   abs(t - median(history)) if len(history) >= 10 else None))
                if errors:
                    by_game[gid] = errors
            entries = [v for vs in by_game.values() for v in vs]
            same = [r for r in entries if r[2] is not None]
            assert same
            turns[f"{low}-{high}"] = dict(
                games=len(by_game), decisions=len(entries),
                medianBankRuleError=median(r[0] for r in entries),
                medianIncrementError=median(r[1] for r in entries),
                within100ms=sum(r[0] <= .1 for r in entries),
                gameBalancedWithin100ms=mean(mean(r[0] <= .1 for r in rs) for rs in by_game.values()),
                matchedTurnDecisions=len(same),
                matchedMedianErrors=dict(bankSixth=median(r[0] for r in same),
                                         increment=median(r[1] for r in same),
                                         sameColorAndTurnV30=median(r[2] for r in same)))
        reports[version] = turns
    save(OUT / "late-clock-bank-rule.json", dict(
        comparison="Own turns 31+, accepted moves at 180+2. For the turn-based baseline require ten v30 reference games for that color and own move number. v30 comparison is in-sample for turn baseline. The bank rule was suggested by previously seen phase medians of v30 and v33; check on individual moves is exploratory.",
        versions=reports))
    for version, bands in reports.items():
        print(version, bands["0-16"])
    opponents = {}
    for team, by_game in opposing.items():
        errors = [e for es in by_game for e in es]
        opponents[team] = dict(games=len(by_game), decisions=len(errors),
                               within100ms=sum(e <= .1 for e in errors), medianError=median(errors))
    save(OUT / "late-clock-opposing-seats.json", dict(
        scope="Opponent seats in the same v30/v33 games, own moves 31+ with less than 16 seconds.",
        teams=opponents))

    own = []
    for spec in read(MATCH / "match-roster.json"):
        side = spec["color"]
        folder = MATCH / "match" / spec["id"]
        receipt = read(folder / "receipt.json")
        assert "FOW_TACTICAL32=tactical" in receipt["commands"][int(side == "black")]
        with gzip.open(folder / "replay.json.gz", "rt") as stream:
            own.append(clocks(json.load(stream), side))
    assert len(own) == 200
    long_games = [g for g in own if len(g) >= 60]
    bands = {}
    for start, end in ((1, 5), (6, 10), (11, 20), (21, 30), (31, 40), (41, 50), (51, 60)):
        rows = [r for g in long_games for r in g[start - 1:end]]
        bands[f"{start}-{end}"] = dict(medianBank=median(r["bank"] for r in rows),
                                       medianSeconds=median(r["elapsed"] for r in rows))
    save(OUT / "v7-long-game-bank.json", dict(games=len(long_games), available=len(own),
         source=str(MATCH.relative_to(ROOT)), bands=bands))
    print("v7 long games", len(long_games), bands["51-60"])


if __name__ == "__main__":
    with compute_slot("Check the late Greek Gift clock rule against each accepted move"):
        main()
