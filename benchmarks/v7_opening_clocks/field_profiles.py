"""Compare clock allocation within games for the archived top-20 versions."""
from collections import Counter, defaultdict
from statistics import median
from benchmarks.v7_opening_clocks.phase_profile import ROOT, OUT, read, save, hash_file, clocks, compute_slot

ARCHIVE = ROOT/"data/public-top20-2026-11-13-v3"


def main():
    plan = read(ARCHIVE/"plan.json")
    manifest = read(ARCHIVE/"manifest.json")
    assert hash_file(ARCHIVE/"plan.json") == manifest["planSha256"]
    teams = {t["name"]:t for t in plan["teams"]}
    games = defaultdict(list)
    exclusions = Counter()
    seen = set()
    for ref in manifest["games"]:
        assert ref["id"] not in seen
        seen.add(ref["id"])
        path = ROOT/ref["path"]
        assert hash_file(path) == ref["sha256"]
        game = read(path)
        assert game["id"] == ref["id"]
        if game["timeControl"] != {"baseSeconds":180,"incrementSeconds":2}:
            exclusions["clock"]+=1
            continue
        for seat in ("white","black"):
            team = game[seat]
            assert teams[team]["activeVersion"] == game[seat+"Version"]
            turns = clocks(game,seat)
            if len(turns)<40:
                exclusions["shortSeats"]+=1
                continue
            g = {"opponent":game["black" if seat=="white" else "white"], "color":seat}
            for start,end in ((1,5),(11,20),(31,40)):
                g[f"{start}-{end}"]=median(r["elapsed"] for r in turns[start-1:end])
            games[team].append(g)
    out={}
    for team, meta in teams.items():
        panel=games[team]
        if not panel:
            continue
        by_cell=defaultdict(list)
        for g in panel:
            by_cell[g["opponent"],g["color"]].append(g["31-40"]-g["11-20"])
        out[team]=dict(rank=meta["rank"],version=meta["activeVersion"],games=len(panel),
            opponents=len({g["opponent"] for g in panel}),colors=Counter(g["color"] for g in panel),
            seconds={b:median(g[b] for g in panel) for b in ("1-5","11-20","31-40")},
            fasterLater=sum(g["31-40"]<g["11-20"] for g in panel),
            medianChange=median(g["31-40"]-g["11-20"] for g in panel),
            medianOpponentColorChange=median(median(ds) for ds in by_cell.values()))
    save(OUT/"historical-field-clock-profiles.json",dict(teams=out,exclusions=exclusions,source=manifest["planSha256"],
        method="Medians within game and then across games, selecting the same seats reaching move 40 for each band. Compare move 31–40 minus 11–20 in the same game. Separately weight each opponent-color cell equally by taking the median of its median change. Rank and versions are frozen at the Nov 13 snapshot. Descriptive only."))
    for t,r in sorted(out.items(),key=lambda entry:entry[1]["rank"])[:8]:
        print(t,r["games"],r["seconds"],r["medianOpponentColorChange"])


if __name__=="__main__":
    with compute_slot("Compare phase clocks within games for all frozen top-20 teams"):
        main()
