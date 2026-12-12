"""Split linked opening/fork groups ahead of optimization and seal both evaluation panels."""

import gzip, json
from pathlib import Path
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ID = "sketch5-v7-history-proposal-2026-11-23-v1"


def family(moves):
    return sha256(" ".join(moves[:8]).encode()).hexdigest()


def digest(p):
    return sha256((ROOT / p).read_bytes()).hexdigest()


def save(p, obj):
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n"
    if p.exists() and p.read_text() != encoded:
        raise FileExistsError(p)
    p.write_text(encoded)


def main():
    sets = [
        "data/quality-games-2026-11-23/" + s + ".jsonl.gz"
        for s in ("local-v4plus", "arena-top30-v4plus")
    ]
    parents = {}
    forks = {}
    games = []

    def find(k):
        parents.setdefault(k, k)
        while parents[k] != k:
            parents[k] = parents[parents[k]]
            k = parents[k]
        return k

    for path in sets:
        with gzip.open(ROOT / path, "rt") as f:
            for r in map(json.loads, f):
                key = family(r["moves"])
                find(key)
                origin = r.get("forkOrigin")
                if origin:
                    a = find(forks.setdefault(origin, key))
                    b = find(key)
                    parents[max(a, b)] = min(a, b)
                held = "arenaId" in r and any(
                    p["name"] in ("duck", "TUM") for p in r["players"].values()
                )
                games.append((r["key"], key, held))
    old = json.loads(
        (
            ROOT / "benchmarks/plans/sketch5-short-stretch-proposal-2026-11-17-v1.json"
        ).read_bytes()
    )
    seen = {
        find(family(json.loads((ROOT / g["path"]).read_bytes())["moves"]))
        for g in old["games"]
    }
    roster = {}
    for game, key, held in games:
        group = find(key)
        bucket = int(group[:8], 16) % 10
        split = "train" if bucket < 7 else "validation" if bucket == 7 else "openings"
        if held:
            if split != "openings":
                continue
            split = "teams"
        if group in seen and split != "train":
            continue
        roster[game] = [split, group]
    file = HERE / "training-roster.json"
    save(file, roster)
    relative = str(file.relative_to(ROOT))
    prior = "results/sketch5-short-stretch-proposal-2026-11-17-v1/model.json"
    names = [
        *sets,
        relative,
        "benchmarks/v7_capacity_search/history.py",
        "benchmarks/v7_capacity_search/train.py",
        "benchmarks/short_stretches/proposal.py",
        "benchmarks/v7_capacity_search/register_model.py",
        "vendor/mit-starter/referee.py",
    ]
    plan = dict(
        id=ID,
        output="results/" + ID,
        seed=34523001,
        roster=relative,
        datasets=sets,
        old=prior,
        hashes={n: digest(n) for n in names},
        remoteHashes={prior: digest(prior)},
        method="Old hidden-move neural prior plus learned residual: 64/48 ReLU action embeddings, masked mean over compatible actions, shared 48-unit scoring layer. Frozen old prior. Softmax cross-entropy over all legal opponent moves reproducing the next private view. Supervised predecessor is the historical position only as a candidate hypothesis. Further private sightings up to +3/+5 plies reconstruct the past. No subsequent frames or game result. Up to three random targets per phase (0-23, 24-63, 64+).",
        split="Union first-eight-ply openings and marked siblings across shards; 70/10/20 by deterministic component hash. Exclude old experiment opening components from validation and test. Hold all duck and TUM games from training/selection; test their actual moves only on test components.",
        fit="One seed, 8 AdamW epochs, LR .001, batch 192. Lock by validation opening-then-game-balanced NLL. Paired 5000-resample opening intervals for improvement against old. Uniform also reported.",
        gate="Require at least 30 games per sealed panel, positive 95% lower bound for NLL improvement vs frozen predecessor, no lower top-one accuracy on either. This validates conditional ranking only. Multi-step replay and live recovery must separately earn any use by the bot.",
    )
    save(ROOT / "benchmarks/plans" / (ID + ".json"), plan)
    from collections import Counter

    print(Counter(x[0] for x in roster.values()))


if __name__ == "__main__":
    main()
