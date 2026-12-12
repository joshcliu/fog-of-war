"""Count slow opening moves from move one, retaining games that end early."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import median

from benchmarks.v7_opening_clocks.phase_profile import ARCHIVE, OUT, ROOT, clocks, read, save


def main():
    manifest = ARCHIVE/"manifest.json"
    refs = {r["id"]:r for r in read(manifest)["games"]}
    seats = defaultdict(list)
    first_actions = defaultdict(Counter)
    for row in read(ARCHIVE/"selection.json"):
        side = "white" if row["white"]=="Greek Gift" else "black"
        version = row[side+"Version"]
        if version not in (30,33):
            continue
        ref = refs[row["id"]]
        raw = (ROOT/ref["path"]).read_bytes()
        assert sha256(raw).hexdigest()==ref["sha256"]
        game = json.loads(raw)
        assert (game["id"],game[side],game[side+"Version"]) == (row["id"],"Greek Gift",version)
        moves = clocks(game,side)
        seats[version,side].append((row["id"],[m["elapsed"] for m in moves[:10]]))
        if moves:
            first_actions[version,side][moves[0]["move"]]+=1
    groups = {}
    for (version,side), rows in sorted(seats.items()):
        band = {}
        for n in (1,2,3,5,8,10):
            reached = [t for _,t in rows if len(t)>=n]
            band[n] = dict(reached=len(reached), endedBefore=len(rows)-len(reached),
                           allOver5=sum(all(s>5 for s in t[:n]) for t in reached),
                           medianSecondsOnThisTurn=median(t[n-1] for t in reached))
        groups[f"v{version}-{side}"] = dict(games=len(rows), ownMove=band)
    save(OUT/"slow-from-first-move.json",dict(manifest=sha256(manifest.read_bytes()).hexdigest(),groups=groups,
         definition="All cached monthly top-30 games of v30/v33 at 180+2. Each cutoff counts only seats that submitted that many moves. Every accepted turn from the first through the cutoff must cost strictly more than five seconds."))
    save(OUT/"initial-actions-by-version.json",{f"v{v}-{s}":a for (v,s),a in first_actions.items()})
    for key,panel in groups.items():
        print(key, {n:(r["allOver5"],r["reached"]) for n,r in panel["ownMove"].items()})


if __name__ == "__main__":
    main()
