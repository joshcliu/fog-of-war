"""Candidate ordering shared by the game-time detector and its replay audit."""
from math import isfinite

from king_information_policy import native_pair


def offers(row):
    if native_pair(row) is None:
        return []
    native = row["move"]
    guard = row["kingGuard"]
    values = guard["values"]
    alternatives = [
        action for action, value in values.items()
        if action != native and isfinite(value) and value >= values[native] - .10
        and guard["counts"].get(action) == [guard["worlds"], 0]
    ]
    return [native, *sorted(alternatives, key=lambda action: (-values[action], action))[:3]]


def preferred(row, pair):
    if row["move"] in pair:
        return row["move"]
    values = row["kingGuard"]["values"]
    return min(pair, key=lambda action: (-values[action], action))
