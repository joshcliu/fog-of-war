"""Frozen comparison mechanics with RC23's private policy-choice validation."""
import hashlib
import inspect
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent / "rc21_matched_work"
PREVIOUS = HERE.parent / "rc22_leverage_forks"
if not LEGACY.is_dir():
    LEGACY = HERE.parent / "rc21-matched-work-20261202-v3"
    PREVIOUS = HERE.parent / "rc22-leverage-forks-20261202-v1"
sys.path.extend((str(LEGACY), str(PREVIOUS)))

from comparison import ARMS, COLORS, sha256
import lab as cow
import runtime

source = inspect.getsource(runtime.make_seat)
stock_flag = 'env["FOW_RC21_AUDIT"] = "1"'
if source.count(stock_flag) != 1:
    raise ValueError("Unrecognized frozen seat initializer")
seat_scope = vars(runtime).copy()
exec(source.replace(stock_flag, 'env["FOW_RC23_AUDIT"] = "1"'), seat_scope)
make_seat = seat_scope["make_seat"]

PLAN = json.loads((HERE / "protocol.json").read_text())
REPEATS = PLAN["repeats"]["perChangedDecision"]
FAMILIES = PLAN["origins"]["familyCount"]


def streams(pair, color, turn=None, repeat=None, fixture=False):
    side = COLORS.index(color)
    if not 0 <= pair < FAMILIES:
        raise ValueError(pair)
    if turn is None:
        if repeat is not None:
            raise ValueError("Unexpected suffix without a decision")
        base = PLAN["origins"]["firstSeed"] + pair
    else:
        if not 1 <= turn <= PLAN["origins"]["maxPlies"] // 2 or not 0 <= repeat < REPEATS:
            raise ValueError((turn, repeat))
        base = PLAN["repeats"]["firstSeed"] + 4000*(2*pair + side) + 4*(turn - 1) + repeat
    if fixture:
        base = PLAN["fixture"]["firstSeed"] + 10_000*side + (0 if turn is None else 2000 + 4*(turn-1) + repeat)
    return [base if i == side else base + PLAN["origins"]["opponentOffset"] for i in range(2)]


def proposal_seed(pair, color, turn):
    key = f"rc23/{streams(pair,color)[COLORS.index(color)]}/{color}/{turn}".encode()
    return int.from_bytes(hashlib.sha256(key).digest()[:8], "big") >> 12


def rival(row):
    raw = row["pairedRawStrategy"]
    policy = row["strategy"]
    stock = row["move"]
    if not isinstance(raw, dict) or stock not in raw or not set(policy) <= set(raw):
        raise ValueError("Incompatible raw and purified policy menus")
    if any(not math.isfinite(p) or not 0 <= p <= 1 + 1e-12 for p in (*raw.values(), *policy.values())):
        raise ValueError("Invalid strategy probability")
    others = [m for m in raw if m != stock and (policy.get(m, 0.) > 0 or raw[m] > 0)]
    return min(others, key=lambda m: (-policy.get(m, 0.), -raw[m], m), default=None)


def validate_policy_row(row):
    other = rival(row)
    if (row["policyRivalAvailable"] != (other is not None) or
        other is not None and (row["pairedPreferred"] != row["move"] or row["pairedAlternative"] != other)
        or other is None and row.get("pairedMismatch", False)):
        raise ValueError(("Incorrect stock/competitor pair", row["move"], other, row.get("pairedAlternative")))
    return other


def validate_decision(detail, row):
    other = validate_policy_row(row)
    if detail["incomplete"]:
        return
    a,b = (detail["answers"][m] for m in ARMS)
    selection = ("stockMove","directEligible","leverage","utilityGap","rootSolverWeight","rawReplyProbability",
                 "headroom","shallowValue","moveAValueBefore","moveBValueBefore","policyABefore","policyBBefore",
                 "purifiedABefore","purifiedBBefore","stockUtilityLeads","shallowAction")
    if any(a[k] != b[k] for k in selection):
        raise ValueError("Origin weights, utilities or policy differ between identical copies")
    pick = row["move"]
    if (other is None or a["stockMove"] != pick or a["proposal"]["moveA"] != pick or a["proposal"]["moveB"] != other
            or not 0 <= a["rootSolverWeight"] <= 1.000001 or not 0 <= a["rawReplyProbability"] <= 1.000001):
        raise ValueError("Wrong stock/competitor action or unsupported probability")
    for suffix,move in (("A",pick), ("B",other)):
        for key,prob in (("purified",row["strategy"].get(move,0.)), ("policy",row["pairedRawStrategy"][move])):
            if not math.isclose(a[key+suffix+"Before"], prob, rel_tol=0, abs_tol=1e-8):
                raise ValueError("Wrong pre-work submitted or raw strategy probability")
    delta = a["moveAValueBefore"] - a["moveBValueBefore"]
    higher = pick if delta >= 0. else other
    expected_room = 1. + a["shallowValue"] if a["shallowAction"] == higher else 1. - a["shallowValue"]
    if (a["stockUtilityLeads"] != (delta >= 0.) or a["shallowAction"] not in (pick, other)
            or abs(a["utilityGap"] - abs(delta)) > 1e-8 or abs(a["headroom"] - expected_room) > 1e-8
            or abs(a["leverage"] - a["rootSolverWeight"] * a["rawReplyProbability"] * a["headroom"]) > 1e-8
            or a["directEligible"] != (a["leverage"] > 1e-12 and a["leverage"]+1e-12 >= a["utilityGap"])):
        raise ValueError("Incorrect influence, utility direction or admission")
    if a["directUsed"] or b["directUsed"] != b["directEligible"]:
        raise ValueError("Wrong completed allocation")
    if not a["directEligible"]:
        for k in ("move","solverMove","resolvedAfter","nodesAfter","evaluatorCallsAfter","moveAValueAfter","moveBValueAfter"):
            if a[k] != b[k]:
                raise ValueError(("Different results for identical ordinary work", k))


def arm_moves(detail, row):
    if detail["incomplete"]:
        return dict.fromkeys(("stock","targeted","independent"),row["move"])
    return dict(stock=row["move"],targeted=detail["answers"]["paired"]["move"],
                independent=detail["answers"]["independent"]["move"])
