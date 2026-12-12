"""Inspect the moves and alternatives in matched private opening branches."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from benchmarks.public_policy.private_stream import export_actor
from benchmarks.v7_opening_clocks.predictable_reply import ARCHIVE, OUT, ROOT, TRAIN, compute_slot, decisions, read, save


def main():
    matched = OUT / "predictable-reply-clocks.json"
    pairs = read(matched)["matched"]
    seats = {(p[arm]["game"], p[arm]["turn"]):(p["parent"], arm, p[arm]["seconds"])
             for p in pairs for arm in ("common","rare")}
    assert len(seats) == 2*len(pairs)
    enrolled = {gid for gid, _ in seats}
    selection = {g["id"]:g for g in read(ARCHIVE/"selection.json")}
    samples = defaultdict(Counter)
    rows = []
    for ref in read(ARCHIVE/"manifest.json")["games"]:
        meta = selection[ref["id"]]
        side = "white" if meta["white"] == "Greek Gift" else "black"
        version = meta[side+"Version"]
        if version not in TRAIN and ref["id"] not in enrolled:
            continue
        raw = (ROOT/ref["path"]).read_bytes()
        assert sha256(raw).hexdigest() == ref["sha256"]
        game = json.loads(raw)
        actor = export_actor(game, side, stop_ply=19) if version==30 else []
        for parent, view, row in decisions(game, side):
            turn = row["turn"]
            ply = 2 * (turn-1) + int(side=="black")
            move = game["frames"][ply+1]["move"]
            if version in TRAIN:
                samples[parent,view][move] += 1
            elif (game["id"],turn) in seats:
                expected,arm,seconds = seats[game["id"],turn]
                assert expected == parent and seconds == row["seconds"]
                legal = actor[turn-1]["features"]["legal"]
                assert actor[turn-1]["features"]["ply"]==ply and actor[turn-1]["target"]==move and move in legal
                rows.append(dict(**row, arm=arm, parent=parent, view=view, move=move, legalMoves=len(legal),
                                 opponent=game["black" if side=="white" else "white"]))
    assert len(rows)==len(seats)
    for r in rows:
        freq = samples[r["parent"],r.pop("view")]
        r["earlierGames"] = freq.total()
        r["earlierSameMove"] = freq[r["move"]]
        r["majorityPredicted"] = bool(freq) and 2*freq[r["move"]] > freq.total()
    bands = {}
    for side in ("black","white"):
        for first,last in ((3,5),(6,10)):
            bands[f"{side}-{first}-{last}"] = group = {}
            for arm in ("common","rare"):
                population = [r for r in rows if r["side"]==side and first<=r["turn"]<=last and r["arm"]==arm]
                fast = [r for r in population if r["seconds"]<1]
                group[arm] = dict(n=len(population), fast=len(fast), parents=len({r["parent"] for r in population}),
                    fastOpponents=len({r["opponent"] for r in fast}), fastForced=sum(r["legalMoves"]==1 for r in fast),
                    fastMedianLegal=median(r["legalMoves"] for r in fast) if fast else None,
                    fastMinimumLegal=min((r["legalMoves"] for r in fast),default=None),
                    fastMatchesEarlierMajority=sum(r["majorityPredicted"] for r in fast),
                    fastWithEarlierExamples=sum(r["earlierGames"]>0 for r in fast),
                    fastMostPlayed=Counter(r["move"] for r in fast))
    save(OUT/"predictable-reply-context.json",dict(matchedHash=sha256(matched.read_bytes()).hexdigest(),
         sourceHash=sha256(Path(__file__).read_bytes()).hexdigest(), byPhase=bands, rows=rows))
    print(json.dumps(bands["black-6-10"],indent=2))


if __name__ == "__main__":
    with compute_slot("Identify the actual choices at fast and slow matched opening branches"):
        main()
