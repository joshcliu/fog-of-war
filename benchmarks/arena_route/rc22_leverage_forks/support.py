"""Reuse the qualified Linux COW seat, referee and exact-work protocol from RC21."""
import hashlib
import inspect
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
LEGACY=HERE.parent/"rc21_matched_work"
if not LEGACY.is_dir():
    LEGACY=HERE.parent/"rc21-matched-work-20261202-v3"
sys.path.append(str(LEGACY))
from comparison import ARMS, COLORS, sha256
import lab as cow
import runtime

# Keep the exact admitted supervisor, worker environment checks and role flags.
# Only the opt-in name for the new read-only audit differs from the RC21 runner.
seat_source=inspect.getsource(runtime.make_seat)
if seat_source.count('env["FOW_RC21_AUDIT"] = "1"')!=1:
    raise ValueError("Unexpected legacy private-seat interface")
seat_scope=vars(runtime).copy()
exec(seat_source.replace('env["FOW_RC21_AUDIT"] = "1"','env["FOW_RC22_AUDIT"] = "1"'),seat_scope)
make_seat=seat_scope["make_seat"]

PLAN=json.loads((HERE/"protocol.json").read_text())
REPEATS=PLAN["repeats"]["perChangedDecision"]
FAMILIES=PLAN["origins"]["familyCount"]


def streams(pair,color,turn=None,repeat=None,fixture=False):
    c=COLORS.index(color)
    if not 0<=pair<FAMILIES:
        raise ValueError(pair)
    if turn is None:
        if repeat is not None:
            raise ValueError("Unexpected suffix without turn")
        base=PLAN["origins"]["firstSeed"]+pair
    else:
        if not 1<=turn<=PLAN["origins"]["maxPlies"]//2 or not 0<=repeat<REPEATS:
            raise ValueError((turn,repeat))
        base=PLAN["repeats"]["firstSeed"]+4000*(2*pair+c)+4*(turn-1)+repeat
    if fixture:
        base=PLAN["fixture"]["firstSeed"]+10_000*c+(0 if turn is None else 2000+4*(turn-1)+repeat)
    return [base if i==c else base+PLAN["origins"]["opponentOffset"] for i in range(2)]


def proposal_seed(pair,color,turn):
    info=f"rc22/{streams(pair,color)[COLORS.index(color)]}/{color}/{turn}".encode()
    return int.from_bytes(hashlib.sha256(info).digest()[:8],"big")>>12


def validate_decision(detail,row):
    if detail["incomplete"]:
        return
    a,b=(detail["answers"][m] for m in ARMS)
    selection=("stockMove","directEligible","leverage","utilityGap","rootSolverWeight","rawReplyProbability",
               "headroom","shallowValue","moveAValueBefore","moveBValueBefore")
    if any(a[k]!=b[k] for k in selection) or a["stockMove"]!=row["move"]:
        raise ValueError("Different stock action, solver pair, or leverage on identical COW state")
    if (a["proposal"]["moveA"]!=row["pairedPreferred"] or a["proposal"]["moveB"]!=row["pairedAlternative"]
            or a["moveAValueBefore"] < a["moveBValueBefore"] or not 0<=a["rootSolverWeight"]<=1.000001
            or not 0<=a["rawReplyProbability"]<=1.000001 or a["headroom"]<0):
        raise ValueError("Invalid top-two pair or raw probability")
    if (abs(a["utilityGap"]-(a["moveAValueBefore"]-a["moveBValueBefore"]))>1e-8 or
        abs(a["leverage"]-(a["rootSolverWeight"]*a["rawReplyProbability"]*a["headroom"]))>1e-8 or
        a["directEligible"]!=(a["leverage"]>1e-12 and a["leverage"]+1e-12>=a["utilityGap"])):
        raise ValueError("Native leverage or admission inconsistent with formula")
    if a["directUsed"] or b["directUsed"]!=b["directEligible"]:
        raise ValueError("Wrong completed allocation for selected target")
    if not a["directEligible"]:
        for k in ("move","solverMove","resolvedAfter","nodesAfter","evaluatorCallsAfter",
                  "moveAValueAfter","moveBValueAfter"):
            if a[k]!=b[k]:
                raise ValueError(("Same independent fallback gave different results",k))


def arm_moves(detail,row):
    if detail["incomplete"]:
        return dict.fromkeys(("stock","targeted","independent"),row["move"])
    return dict(stock=row["move"],targeted=detail["answers"]["paired"]["move"],
                independent=detail["answers"]["independent"]["move"])
