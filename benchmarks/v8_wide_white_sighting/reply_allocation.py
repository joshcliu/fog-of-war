"""Reference calculation for choosing which opponent replies deserve another expansion."""
from collections import defaultdict
from dataclasses import dataclass
from math import isclose, isfinite


@dataclass(frozen=True)
class ReplyRow:
    private_prefix: tuple[str, ...]
    observation: str
    menu: tuple[str, ...]
    mass: float  # Joint probability of this root and our proposed action in the planning probe.
    reply_prior: tuple[float, ...]
    reply_values: tuple[float, ...]  # Estimated game points for the responding player.


def prioritize(rows):
    """Project forecasts onto observable information before selecting a threatening reply."""
    groups = defaultdict(list)
    for row in rows:
        if (not row.menu or tuple(sorted(set(row.menu))) != row.menu
                or len(row.reply_values) != len(row.menu) or len(row.reply_prior) != len(row.menu)
                or not isfinite(row.mass) or row.mass < 0
                or any(not 0 <= p <= 1 for p in (*row.reply_prior, *row.reply_values))
                or not isclose(sum(row.reply_prior), 1., abs_tol=1e-7)):
            raise ValueError("Invalid private reply row")
        if row.mass:
            groups[row.private_prefix, row.observation, row.menu].append(row)
    ranked = []
    for key, members in groups.items():
        menu = key[-1]
        mass = sum(row.mass for row in members)
        expected = [sum(r.mass*r.reply_values[i] for r in members)/mass for i in range(len(menu))]
        probabilities = [sum(r.mass*r.reply_prior[i] for r in members)/mass for i in range(len(menu))]
        likely = max(range(len(menu)), key=probabilities.__getitem__)
        # Prefer a likely reply on a value tie, so ties cannot create artificial urgency.
        best = max(range(len(menu)), key=lambda i: (expected[i], probabilities[i]))
        gain = expected[best] - sum(p*v for p, v in zip(probabilities, expected))
        ranked.append(dict(information=key, mass=mass, likely=menu[likely],
                           challenge=menu[best], priority=mass*max(0., gain)))
    return sorted(ranked, key=lambda row: (-row["priority"], row["information"]))
