"""Choose between two legal proposals evaluated from the acting player's private history."""
import math


def decide(first, other, guards):
    decision = dict(move=first, reason="agreement" if first == other else "incomplete evidence")
    if first == other or len(guards) != 2:
        return decision
    margins = []
    for guard in guards:
        if not guard or not guard.get("completed"):
            return decision
        values = guard.get("values", {})
        counts = guard.get("counts", {})
        if not all(move in counts and math.isfinite(values.get(move, math.nan)) for move in (first, other)):
            return decision
        first_n, first_loss = counts[first]
        other_n, other_loss = counts[other]
        if first_n <= 0 or first_n != other_n:
            return decision
        if first_loss == 0 and other_loss > 0:
            return dict(move=first, reason="immediate king risk")
        margins.append(values[other] - values[first])
    change = sum(margins) > 0
    return dict(move=other if change else first, reason="mean search value", margins=margins)
