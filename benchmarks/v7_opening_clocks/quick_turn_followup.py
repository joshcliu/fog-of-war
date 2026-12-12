"""Follow the first fast opening reply in each game while the bank is still high."""
from collections import defaultdict

from benchmarks.v7_opening_clocks.phase_profile import ARCHIVE, OUT, ROOT, clocks, compute_slot, hash_file, read, save


def main():
    manifest = ARCHIVE / "manifest.json"
    refs = {r["id"]: r for r in read(manifest)["games"]}
    panels = defaultdict(list)
    for meta in read(ARCHIVE / "selection.json"):
        side = "white" if meta["white"] == "Greek Gift" else "black"
        version = meta[side + "Version"]
        if version not in (30, 33):
            continue
        ref = refs[meta["id"]]
        source = ROOT / ref["path"]
        assert hash_file(source) == ref["sha256"]
        game = read(source)
        assert (game["id"], game[side], game[side + "Version"]) == (meta["id"], "Greek Gift", version)
        moves = clocks(game, side)
        index = next((i for i, row in enumerate(moves[:10])
                      if row["bank"] >= 90 and row["elapsed"] < 1
                      and any(prev["elapsed"] > 5 for prev in moves[:i])), None)
        event = dict(game=meta["id"])
        if index is not None:
            event.update(turn=index + 1, bank=moves[index]["bank"], fast=moves[index]["elapsed"],
                         following=[row["elapsed"] for row in moves[index+1:index+4]])
        panels[f"v{version}-{side}"].append(event)
    report = {}
    for label, rows in panels.items():
        events = [r for r in rows if "turn" in r]
        complete = [r["following"] for r in events if len(r["following"]) == 3]
        next_turns = [r["following"][0] for r in events if r["following"]]
        report[label] = dict(games=len(rows), qualifying=len(events), nextObserved=len(next_turns),
                             nextOver5=sum(t > 5 for t in next_turns), nextThreeObserved=len(complete),
                             over5WithinThree=sum(max(ts) > 5 for ts in complete))
    save(OUT / "opening-quick-turn-followup.json", dict(
        definition="First subsecond move among own moves 1–10 after a move over five seconds. Require at least 90 seconds in the bank at the fast move. Show complete follow-up denominators. Observational, one event per game.",
        manifest=hash_file(manifest), groups=report, games=panels))
    print(report)


if __name__ == "__main__":
    with compute_slot("Check whether early fast replies persist in public games"):
        main()
