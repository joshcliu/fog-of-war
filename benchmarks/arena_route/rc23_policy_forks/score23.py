"""Use the matched RC22 estimator and verify every new contender choice."""
from collections import Counter
from support import validate_policy_row
from score22 import PAIRS, final, read, verify_origin as verify_forks


def verify_origin(build, pair, color, gate):
    row = verify_forks(build, pair, color, gate)
    game = read(build / f"origin-{pair:02d}-{color}" / "prefix.json.gz")
    availability = Counter()
    for turn in game["trace"]:
        if turn["side"] != color or turn["decisionSource"] != "search":
            continue
        if not turn.get("pairedAuditSearch"):
            raise ValueError("Missing audit on a completed stock search")
        other = validate_policy_row(turn)
        availability["auditedSearches"] += 1
        if other is None:
            availability["noPolicyRival"] += 1
        else:
            category = "positivePurifiedRival" if turn["strategy"].get(other,0.) > 0 else "rawOnlyRival"
            availability[category] += 1
            if not turn["pairedMismatch"]:
                availability["rivalWithoutMismatch"] += 1
    if availability["auditedSearches"] != (
            availability["noPolicyRival"] + availability["rivalWithoutMismatch"] + row["counts"]["opportunities"]):
        raise ValueError("Stock decision classification differs from the fork ledger")
    row["counts"].update(availability)
    return row
