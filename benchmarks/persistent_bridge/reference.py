"""Audit cross-observation samples using only the independent Python rules."""
import math
from benchmarks.frontier_bridge.reference import choices, expected_partition
from benchmarks.weighted_belief import reference as ref


def target(case, model, odds, head, depth=None):
    table = ref.initial(case['fen'], case.get('repetitions', ''))
    for event in case['events'][:depth]:
        table = ref.step(table, event, case['side'], model, odds, head)
    return table


def check_partition(snapshot, case, model, odds, head):
    prefix = dict(case, events=case['events'][:snapshot['endpoint']])
    actual = expected_partition(snapshot['parts'], prefix, model, odds, head)
    scale = math.exp(snapshot['logEvidence'])
    ref.compare({k: v * scale for k, v in actual.items()}, target(prefix, model, odds, head))


def verify(row, snapshot, case, model, odds, head, cache=None):
    assert row['targetDepth'] == len(case['events'])
    assert row['sourceEndpoint'] == snapshot['endpoint']
    assert math.isclose(row['sourceLogEvidence'], snapshot['logEvidence'], abs_tol=1e-12)
    part = snapshot['parts'][row['origin']]
    assert row['source'] == part
    depth = part['depth']; fen, reps = part['fen'], part['repetitions']
    assert row['originDepth'] == depth
    upper = math.fsum(p['mass'] for p in snapshot['parts'])
    assert math.isclose(row['upper'], upper, rel_tol=1e-10)
    weight = upper; log_weight = snapshot['logEvidence'] + math.log(upper)
    factors = []; actions = row['actions']; consumed = 0; rejected = False
    for event in case['events'][depth:]:
        remaining = part['remaining'] if consumed == 0 and part['kind'] == 2 else None
        key = (fen, reps, depth + consumed, tuple(remaining) if remaining is not None else None)
        if cache is not None and key in cache: options, z = cache[key]
        else:
            options, z = choices(fen, reps, event, case['side'], model, odds, head, remaining)
            if cache is not None: cache[key] = (options, z)
        factors.append(z); weight *= z
        if z == 0: rejected = True; break
        log_weight += math.log(z)
        assert consumed < len(actions) and actions[consumed] in options
        fen, reps, _ = options[actions[consumed]]; consumed += 1
    assert len(actions) == consumed and row['depth'] == depth + consumed
    assert (row['fen'], row['repetitions']) == (fen, reps)
    assert len(factors) == len(row['factors'])
    for a, b in zip(factors, row['factors']):
        assert math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-14)
    assert abs(weight - row['weight']) <= 1e-10 * max(upper, 1e-300)
    if rejected: assert row['globalLogWeight'] is None
    else:
        assert row['depth'] == len(case['events'])
        assert math.isclose(log_weight, row['globalLogWeight'], rel_tol=1e-10, abs_tol=1e-12)
    return (fen, reps), 0. if rejected else math.exp(log_weight)
