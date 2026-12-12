"""Frozen seat assignments and validation for the follow-up live-fork study."""
import hashlib
import json
import re
from pathlib import Path

COLORS = ("white", "black")
ARMS = ("independent", "paired")
FAMILIES = 32
REPEATS = 4
BASE_SEED = 4_214_000_001
SUFFIX_SEED = 4_217_000_001
ROLE_OFFSET = 1_000_000
UCI = re.compile(r"[a-h][1-8][a-h][1-8][qrbn]?\Z")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def admission(audit):
    directory = Path(audit)
    if (directory / "error.json").exists():
        raise ValueError("Stock audit has an error receipt")
    decision = json.loads((directory / "decision.json").read_text())
    total = decision["total"]
    if (decision["passed"] is not True or total["games"] != 128
            or total["gamesWithFirstMismatch"] < 13 or total["forfeits"] != 0
            or any(decision["byColor"][c]["games"] != 64 for c in COLORS)):
        raise ValueError("Stock opportunity gate is incomplete or failed")
    if sha256(directory / "field/verified.jsonl") != decision["ledgerSHA256"]:
        raise ValueError("Stock opportunity ledger fingerprint differs")
    return sha256(directory / "decision.json")


def seeds(pair, color, repeat=None):
    if not 0 <= pair < FAMILIES or color not in COLORS:
        raise ValueError((pair, color))
    target = BASE_SEED + pair
    if repeat is not None:
        if not 0 <= repeat < REPEATS:
            raise ValueError(repeat)
        target = SUFFIX_SEED + REPEATS * (2 * pair + COLORS.index(color)) + repeat
    return [target if seat == color else target + ROLE_OFFSET for seat in COLORS]


def proposal_seed(pair, color, decision):
    payload = f"rc21-lab-work-v1/{BASE_SEED + pair}/{color}/{decision}".encode()
    # Remains exact even in older native metric writers that pass numbers via double.
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") >> 12


def checked_pair(answers, row, seed, menus, updates):
    """Count actual published whole menus and complete updates on the same proposal."""
    incomplete = {}
    for arm in ARMS:
        item = answers[arm]
        if item["mode"] != arm or item["proposalSeed"] != seed or type(item["complete"]) is not bool:
            raise ValueError(("Unknown work receipt", arm, item))
        if item["complete"] is False:
            if item.get("reason") not in ("bank", "noIndependentTarget", "menuQuota", "iterationQuota"):
                raise ValueError(("Unclassified incomplete comparison", arm, item))
            incomplete[arm] = item["reason"]
            continue
        if (type(item["published"]) is not int or item["published"] != menus
                or type(item["updates"]) is not int or item["updates"] != updates):
            raise ValueError(("Wrong completed-work counts", arm, item))
        if not (0 <= item["nodesBefore"] <= item["nodesAfter"]
                and 0 <= item["evaluatorCallsBefore"] <= item["evaluatorCallsAfter"]
                and item["workMicros"] >= 0):
            raise ValueError(("Missing or decreasing native work counters", arm, item))
        proposal = item["proposal"]
        if (not item["originKey"] or not item["proposalKey"] or not proposal["rootKey"]
                or (proposal["moveA"], proposal["moveB"]) != (row["pairedPreferred"], row["pairedAlternative"])
                or not UCI.fullmatch(proposal["reply"]) or not UCI.fullmatch(item["move"])):
            raise ValueError(("Inconsistent private search proposal", arm, item))
        before, after = item["resolvedBefore"], item["resolvedAfter"]
        if (len(before) != 2 or len(after) != 2 or any(type(v) is not bool for v in before + after)
                or sum(before) != 1 or any(b and not a for b, a in zip(before, after))):
            raise ValueError(("Invalid coverage for the selected action/reply pair", arm, before, after))
    if incomplete:
        return dict(changed=False, incomplete=incomplete, completedCoverage=None)
    first, second = (answers[arm] for arm in ARMS)
    for field in ("originKey", "proposalKey", "proposal", "resolvedBefore", "nodesBefore", "evaluatorCallsBefore"):
        if first[field] != second[field]:
            raise ValueError(("Comparator sampled a different origin/proposal", field))
    if any("siblings" in a for a in (first, second)):
        for item in (first, second):
            group = item["siblings"]
            if not 0 <= group["bothBefore"] <= group["bothAfter"] <= group["eligible"]:
                raise ValueError(("Inconsistent aggregate coverage", group))
        for field in ("catalogKey", "eligible", "bothBefore"):
            if first["siblings"][field] != second["siblings"][field]:
                raise ValueError(("Different aggregate sibling catalog", field))
    return dict(changed=first["move"] != second["move"], incomplete={},
                completedCoverage={arm: all(answers[arm]["resolvedAfter"]) for arm in ARMS})
