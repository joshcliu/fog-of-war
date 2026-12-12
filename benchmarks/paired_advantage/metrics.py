"""Family-weighted two-action metrics for any positive repeat count."""
import math
from benchmarks.action_value.metrics import average, choices, gains, groups, interval, weights


def mean_bounds(outcomes):
    assert outcomes and all(v is None or v in (0., .5, 1.) for v in outcomes)
    n = len(outcomes)
    known = sum(v for v in outcomes if v is not None)
    return known / n, (known + sum(v is None for v in outcomes)) / n


def gap_bounds(row):
    assert len(row['outcomes']) == 2
    a, b = row['outcomes']
    assert len(a) == len(b) and a
    al, ah = mean_bounds(a)
    bl, bh = mean_bounds(b)
    return bl - ah, bh - al


def gap_error(row, prediction):
    assert len(prediction) == 2 and all(math.isfinite(float(p)) and 0 <= p <= 1 for p in prediction)
    delta = float(prediction[1]) - float(prediction[0])
    lo, hi = gap_bounds(row)
    nearest = min(hi, max(lo, delta))
    return (delta - nearest) ** 2, max((delta - lo) ** 2, (delta - hi) ** 2)


def brier_bounds(row, prediction):
    assert len(prediction) == 2 and len(row['outcomes']) == 2
    assert len(row['outcomes'][0]) == len(row['outcomes'][1]) > 0
    lo = hi = 0.
    for ys, p in zip(row['outcomes'], prediction):
        assert math.isfinite(float(p)) and 0 <= p <= 1
        mean_bounds(ys)
        for y in ys:
            if y is None:
                hi += max(p * p, (1 - p) ** 2)
            else:
                lo += (p - y) ** 2
                hi += (p - y) ** 2
    denominator = sum(map(len, row['outcomes']))
    return lo / denominator, hi / denominator


def policy_score(rows, selected):
    assert len(rows) == len(selected) and all(a in (0, 1) for a in selected)
    bounds = [mean_bounds(r['outcomes'][a]) for r, a in zip(rows, selected)]
    return dict(lower=average(rows, [x[0] for x in bounds]),
                upper=average(rows, [x[1] for x in bounds]),
                alternativeFraction=average(rows, selected))


def score(rows, predictions):
    assert len(rows) == len(predictions)
    b = [brier_bounds(r, p) for r, p in zip(rows, predictions)]
    g = [gap_error(r, p) for r, p in zip(rows, predictions)]
    policy = policy_score(rows, choices(predictions))
    return dict(brierLower=average(rows, [x[0] for x in b]),
                brierUpper=average(rows, [x[1] for x in b]),
                gapMseLower=average(rows, [x[0] for x in g]),
                gapMseUpper=average(rows, [x[1] for x in g]),
                scoreLower=policy['lower'], scoreUpper=policy['upper'],
                alternativeFraction=policy['alternativeFraction'],
                parents=len(rows), groups=len({r['group'] for r in rows}))


def compare(rows, predictions, absolute, seed):
    model = score(rows, predictions)
    baseline = score(rows, absolute)
    selected = choices(predictions)
    over_original = interval(rows, gains(rows, selected, [0] * len(rows)), seed)
    over_absolute = interval(rows, gains(rows, selected, choices(absolute)), seed)
    improvement = interval(rows, [gap_error(r, b)[0] - gap_error(r, p)[1]
                                 for r, p, b in zip(rows, predictions, absolute)], seed)
    passed = (over_original['mean'] >= .03 and over_original['lower'] > 0
              and over_absolute['mean'] >= .01 and over_absolute['lower'] > 0
              and model['gapMseUpper'] <= .95 * baseline['gapMseLower']
              and improvement['lower'] > 0)
    return dict(passed=passed, model=model, baseline=baseline,
                gainOverOriginal=over_original, gainOverAbsolute=over_absolute,
                gapErrorImprovement=improvement)
