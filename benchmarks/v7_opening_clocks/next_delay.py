"""Test whether update duration improves a next-turn clock forecast across opponent styles."""
from collections import Counter, defaultdict
from random import Random
from statistics import mean

from benchmarks.v7_opening_clocks.bank_reserve import PLAN, archive, key
from benchmarks.v7_opening_clocks.phase_profile import MATCH, OUT, ROOT, compute_slot, read, save


def observations(panel):
    for spec, turns in panel:
        for turn, (current, following) in enumerate(zip(turns, turns[1:]), 1):
            native = current["native"]
            if turn > 10 and native.get("decisionSource") == "search":
                _, bucket = key(turn, native["positions"])
                yield (spec["seed"], spec["id"], bucket, native["beliefSeconds"] > 2,
                       following["elapsed"] > 5)


def fit(panel):
    count, slow = Counter(), Counter()
    for _, _, bucket, heavy, outcome in observations(panel):
        for group in ((), (bucket,), (bucket, heavy)):
            count[group] += 1
            slow[group] += outcome
    return count, slow


def score(panel, count, slow):
    seeded = defaultdict(list)
    games = set()
    error = [0.0, 0.0]
    for seed, game, bucket, heavy, outcome in observations(panel):
        rates = []
        rate = (slow[()] + 1) / (count[()] + 2)
        for group in ((bucket,), (bucket, heavy)):
            rate = (slow[group] + 20 * rate) / (count[group] + 20)
            rates.append(rate)
        losses = [(rate - outcome) ** 2 for rate in rates]
        games.add(game)
        seeded[seed].append(losses[0] - losses[1])
        for index, loss in enumerate(losses):
            error[index] += loss
    sums = [(sum(vals), len(vals)) for vals in seeded.values()]
    n = sum(size for _, size in sums)
    rng = Random(2472980025)
    samples = []
    for _ in range(4000):
        chosen = rng.choices(sums, k=len(sums))
        samples.append(sum(x for x, _ in chosen) / sum(size for _, size in chosen))
    samples.sort()
    return dict(games=len(games), seedGroups=len(sums), decisions=n, brier=[v / n for v in error],
                gain=mean(v for values in seeded.values() for v in values),
                pairedSeedInterval=[samples[100], samples[3899]])


def main():
    natural = archive(MATCH, fixed_white=False)
    forced = archive(ROOT / read(PLAN)["externalSource"], fixed_white=True)
    count, slow = fit([g for g in natural if g[0]["seed"] % 2 == 0])
    panels = {"v6": [g for g in natural if g[0]["seed"] % 2],
              **{s: [g for g in forced if g[0]["opponent"] == s] for s in ("v4", "v7")}}
    results = {k: score(v, count, slow) for k, v in panels.items()}
    save(OUT / "next-delay-forecast.json", dict(
        method="Retrospective check after the serial pattern was observed in natural games. Fit only on even natural seed pairs. Forecast whether the next accepted move costs over five seconds given another accepted turn and a complete current search after move ten. Use the existing phase and board-count buckets, then add whether current belief work cost over two seconds. Each subgroup probability shrinks by 20 pseudo-observations toward its parent. Decision-weighted Brier losses and 4000 paired bootstrap draws by seed. The external panels use forced White openings. A forecast contains no strength result.",
        results=results))
    print(results)


if __name__ == "__main__":
    with compute_slot("Evaluate private next-turn delay forecasts across three opponents"):
        main()
