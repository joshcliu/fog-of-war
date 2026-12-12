"""Join post-decision observations to arena outcomes and verify cohort coverage."""
import argparse
import json
from collections import Counter
from pathlib import Path


def write_report(base, summary):
    lines = ["# Fogitos v15 hidden-defender audit", "",
             f"{summary['games']} top-20 arena games, {summary['captures']} non-king captures on occupied squares "
             f"and {summary['hiddenRecaptures']} immediate recaptures by a piece whose origin was hidden. "
             f"{summary['costlyCases']} cost at least two material points after an immediate takeback.",
             "", f"The actual reply was expanded in {summary['hiddenStages'].get('reply_expanded', 0)} "
             f"of {summary['hiddenRecaptures']} hidden recaptures on the first pass. Across the costly "
             f"positions it was expanded in {summary['costlyAllSeeds'].get('reply_expanded', 0)} of "
             f"{len(summary['costlyBySeed'])} reconstructions. The reconstructed bot repeated the arena "
             f"capture in {summary['costlyReproduced']} of those reconstructions.",
             "", "Each row below replays the recorded Fogitos private history up to the capture. "
             "The full belief is the pool of compatible boards that v15 retained on that decision. "
             "A matching board must allow the actual piece to recapture from the actual square. "
             "The search columns count only roots compatible with the current observation history. "
             "An expanded reply has an explicit child in that root's search tree. "
             "Weight is normalized within the corresponding pool or search roots.",
             "", "| Game | Ply | Seed index | Move / reply | Belief boards | Belief weight | Search roots | Root weight | Roots with reply expanded | Replay choice |",
             "|---|---:|---:|---|---:|---:|---:|---:|---:|---|"]
    for item in sorted(summary["costlyBySeed"], key=lambda x:(x["id"],x["ply"],x["replica"])):
        game = item["id"]
        lines.append(f"| [{item['opponent']}](https://www.mit.edu/~6.7980/fow/?tab=arena&game={game}) "
                     f"| {item['ply']} | {item['replica']} | {item['capture']} / {item['reply']} "
                     f"| {item['poolCount']}/{item['pool']} | {100*item['poolMass']:.3g}% "
                     f"| {item['rootCount']}/{item['roots']} | {100*item['rootMass']:.3g}% "
                     f"| {item['expanded']} | {item['choice']} ({item['source']}) |")
    lines += ["", f"All {summary['completedReplays']} scheduled private-history walks completed. "
              f"In the first reconstruction the final action matched the arena in {summary['capturesReproduced']} "
              f"of {summary['captures']} captures. Three seeds per costly position show sampling and "
              "wall-clock variation. The arena's exact seed and live tree are unavailable in the public replay.",
              "", "The earlier run outside the package directory was excluded. Each decision in the replacement "
              "run required the packaged move table and opening book to be loaded and attached to the belief. "
              "The independent grader verified the complete move roster and zero missing-resource errors.",
              "", "[Full counts and seed records](summary.json) · [Frozen build and model checksums](evidence/audit-hashes.txt)"]
    (base / "report.md").write_text("\n".join(lines) + "\n")


def grade(label, row):
    pool, roots = row["pool"], row["roots"]
    key = label["defender"]
    pool_count, pool_mass, _ = pool["defenders"].get(key, [0, 0, 0])
    root_count, root_mass, expanded = roots["defenders"].get(key, [0, 0, 0])
    assert 0 <= expanded <= root_count <= roots["n"]
    assert 0 <= pool_count <= pool["n"]
    if not pool["n"]:
        stage = "empty_belief"
    elif not pool_count and not root_count:
        stage = "absent_in_belief"
    elif not roots["n"]:
        stage = "no_search_roots"
    elif not root_count:
        stage = "missing_in_roots"
    elif not expanded:
        stage = "represented_unexpanded"
    else:
        stage = "reply_expanded"
    return dict(id=row["id"], ply=row["ply"], seed=row["seed"], replica=row["replica"],
                opponent=label["opponent"], color=label["color"], net=label["net"],
                capture=row["arenaMove"], reply=label["reply"], defender=key, stage=stage,
                pool=pool["n"], poolCount=pool_count, poolMass=pool_mass,
                roots=roots["n"], rootCount=root_count, rootMass=root_mass,
                expanded=expanded, choice=row["choice"], source=row["source"],
                policyForArenaMove=row["probability"], reproduced=row["arenaMove"] == row["choice"],
                poolAnyHiddenMass=pool["anyHidden"][1], rootsAnyHiddenMass=roots["anyHidden"][1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    base = parser.parse_args().directory
    labels = json.loads((base / "labels.json").read_text())
    cases = {(item["id"], item["ply"]): item for item in labels}
    repeats = json.loads((base / "repeat-through.json").read_text())
    private = list((base / "private").glob("*.json"))
    rows = base / "evidence/rows"
    assert (base / "evidence/completed").is_file()
    jobs = {(p.stem, 0) for p in private} | {
        (game, replica) for game in repeats for replica in (1, 2)
    }
    for game, replica in jobs:
        log = (base / "evidence/logs" / f"{game}-{replica}.log").read_text()
        if "not loaded" in log or "playing without" in log or "Traceback" in log:
            raise RuntimeError(f"invalid worker log for {game}-{replica}")
    assert {f.stem for f in rows.glob("*.done")} == {
        f"{game}-{replica}" for game, replica in jobs
    }
    primary, hidden, first = [], [], []
    for game, replica in sorted(jobs):
        expected = {ply for (gid, ply) in cases if gid == game
                    and (not replica or ply <= repeats[game])}
        actual = set()
        for line in (rows / f"{game}-{replica}.jsonl").read_text().splitlines():
            row = json.loads(line)
            ply = row["ply"]
            assert (row["id"], row["replica"]) == (game, replica) and ply not in actual
            actual.add(ply)
            label = cases[game, ply]
            assert row["arenaMove"] == label["move"]
            if not replica:
                first.append(row)
            if label["hidden"]:
                item = grade(label, row)
                if not replica:
                    hidden.append(item)
                if label["costly"]:
                    primary.append(item)
        assert actual == expected, (game, replica, expected ^ actual)
    assert len(first) == len(labels) == len(cases)
    first_primary = [p for p in primary if p["replica"] == 0]
    assert len(primary) == 3 * len(first_primary)
    result = dict(games=len(private), completedReplays=len(jobs),
                  captures=len(first), capturesReproduced=sum(r["choice"] == r["arenaMove"] for r in first),
                  hiddenRecaptures=len(hidden), hiddenStages=Counter(x["stage"] for x in hidden),
                  costlyCases=len(first_primary), costlyFirstPass=Counter(x["stage"] for x in first_primary),
                  costlyAllSeeds=Counter(x["stage"] for x in primary),
                  costlyReproduced=sum(x["reproduced"] for x in primary),
                  hiddenFirstPass=hidden, costlyBySeed=primary)
    (base / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    write_report(base, result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("costlyBySeed", "hiddenFirstPass")}, indent=2))


if __name__ == "__main__":
    main()
