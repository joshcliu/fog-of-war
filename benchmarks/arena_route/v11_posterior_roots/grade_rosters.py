"""Grade complete seed blocks. Keep both colors together in every resample."""
import itertools
import random
from statistics import mean

ARMS = ("stock", "warm", "cold")
COLORS = ("white", "black")


def interval(values):
    ordered = sorted(values)
    last = len(ordered)-1
    return [ordered[int(last*.025)], ordered[int(last*.975)]]


def grade(rows, pairs, *, draws=10000):
    by_key = {(r["pair"], r["arm"], r["color"]): r for r in rows}
    expected = set(itertools.product(range(pairs), ARMS, COLORS))
    if set(by_key) != expected or len(by_key) != len(rows):
        raise ValueError("Missing, duplicated or unregistered game")
    for pair, color in itertools.product(range(pairs), COLORS):
        if len({(by_key[pair,a,color]["candidateSeed"], by_key[pair,a,color]["opponentSeed"]) for a in ARMS}) != 1:
            raise ValueError(("Unmatched role seeds", pair, color))
    columns = {}
    arms = {}
    for arm in ARMS:
        arm_rows = [r for r in rows if r["arm"] == arm]
        values = [r["points"] for r in arm_rows]
        if any(p not in {0,.5,1} for p in values):
            raise ValueError("Invalid game points")
        columns[arm] = [mean(by_key[i,arm,c]["points"] for c in COLORS) for i in range(pairs)]
        arms[arm] = dict(points=sum(values), games=len(values), W=values.count(1), D=values.count(.5),
                         L=values.count(0), rate=mean(values), colors={
                             c:sum(r["points"] for r in arm_rows if r["color"] == c) for c in COLORS},
                         turns={k:sum(r["rootMetrics"].get(k,0) for r in arm_rows)
                                for k in ("searched","measured","selected","expandedOverlap","reused")})
    contrasts = {}
    prefix_counts = {}
    for a,b in (("warm","stock"),("cold","stock"),("warm","cold")):
        key = a+"-"+b
        columns[key] = [x-y for x,y in zip(columns[a],columns[b])]
        contrasts[key] = {"mean":mean(columns[key]),"colors":{
            c:(arms[a]["colors"][c]-arms[b]["colors"][c])/pairs for c in COLORS}}
        prefixes = [(by_key[i,a,c]["opening"],by_key[i,b,c]["opening"]) for i,c in itertools.product(range(pairs),COLORS)]
        prefix_counts[key] = {str(k): sum(len(x)>=k and len(y)>=k and x[:k]==y[:k] for x,y in prefixes) for k in (2,4,8)}
    rng = random.Random(451738)
    samples = {key:[] for key in columns}
    for _ in range(draws):
        indices = rng.choices(range(pairs), k=pairs)
        for key, values in columns.items():
            samples[key].append(sum(values[i] for i in indices)/pairs)
    for key, values in samples.items():
        (arms if key in arms else contrasts)[key]["ci95"] = interval(values)
    passes = [a for a in ("warm","cold") if arms[a]["ci95"][0]>.5 and contrasts[a+"-stock"]["ci95"][0]>0]
    selected = max(passes,key=lambda a:arms[a]["rate"]) if passes else None
    return dict(arms=arms, pairedDifferences=contrasts, matchedPrefixCounts=prefix_counts,
                prefixDenominator=2*pairs, seedBlocks=pairs, bootstrapDraws=draws, eligible=passes,
                selectedForReplication=selected, forfeitCount=0, workerErrorCount=0)
