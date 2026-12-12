"""Frozen, opt-in reranking function for completed opening evaluations."""
import math


def choose(entry, chosen, legal, guard, digest, endpoint, source, interrupted, error=None):
    if not entry or source != "search" or interrupted or error is not None or not guard:
        return chosen
    suggestion = entry["move"]
    if suggestion == chosen or chosen not in legal or suggestion not in legal:
        return chosen
    if (not guard.get("completed") or guard.get("changed") or guard.get("digest") != digest
            or guard.get("endpoint") != endpoint or guard.get("output") != chosen):
        return chosen
    n = guard.get("worlds", 0)
    counts = guard.get("counts", {})
    values = guard.get("values", {})
    for action in (chosen, suggestion):
        pair = counts.get(action, [])
        if (len(pair) != 2 or n <= 0 or pair[0] != n or not 0 <= pair[1] <= n
                or not math.isfinite(values.get(action, float("nan")))):
            return chosen
    probability = entry["probability"]
    if not 0 <= probability <= 1 or counts[suggestion][1] > counts[chosen][1]:
        return chosen
    if values[suggestion] + .05 * probability > values[chosen]:
        return suggestion
    return chosen
