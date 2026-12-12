"""Grade the first eligible decision in each game and retain all searched-turn denominators."""
from collections import Counter
import hashlib
import json
import random


COUNTS = (
    "pairedEligibleRoots", "pairedMismatchRoots", "pairedCommonReplies", "pairedMismatchReplies",
    "pairedOnPathRoots", "pairedVerifiedRoots", "pairedMissingTerminal", "pairedAuditMicros",
)


def game_summary(path, game, color):
    frames=game["frames"]
    seat=int(color=="black")
    expected_moves=[frames[i+1]["move"] for i in range(seat,len(frames)-1,2)]
    data = path.read_bytes()
    turns = [json.loads(line) for line in data.splitlines()]
    if [t["move"] for t in turns] != expected_moves:
        raise ValueError(("Audit moves differ from submitted actions", path))
    results = dict(turns=len(turns), nativeTurns=0, searchTurns=0, eligibleTurns=0, mismatchTurns=0,
                   eligibleMassSum=0.0, mismatchMassSum=0.0, elapsedMicros=[], coverage=[0]*16,
                   fallbacks=Counter(), first=None, metricsSHA256=hashlib.sha256(data).hexdigest())
    for seq, t in enumerate(turns, 1):
        if seq != t["decision"]:
            raise ValueError(("Broken turn sequence", path, seq))
        source = t["decisionSource"]
        if source != "search":
            results["fallbacks"][source] += 1
        if source == "deadline" and "choice" not in t:
            continue
        if t.get("pairedAudit") != True:
            raise ValueError(("Missing instrumented native result", path, seq, source))
        results["nativeTurns"] += 1
        if any(t[k]<0 for k in COUNTS):
            raise ValueError(("Negative count", path, seq))
        hist = t["pairedCoverage"]
        if len(hist)!=16 or any(type(v) not in (int,float) or v<0 or not float(v).is_integer() for v in hist):
            raise ValueError(("Invalid coverage matrix",path,seq))
        if sum(hist)!=t["pairedCommonReplies"] or t["pairedMismatchReplies"]+t["pairedMissingTerminal"]!=sum(hist[i*4+j] for i in range(4) for j in range(4)
                if (i>=2)!=(j>=2)):
            raise ValueError(("Inconsistent reply counts",path,seq,hist))
        if not (0 <= t["pairedMismatchRoots"] <= t["pairedEligibleRoots"] <= t["pairedVerifiedRoots"] <= t["pairedOnPathRoots"]):
            raise ValueError(("Inconsistent root counts",path,seq))
        if (bool(t["pairedEligible"]) != bool(t["pairedEligibleRoots"]) or
                bool(t["pairedMismatch"]) != bool(t["pairedMismatchRoots"]) or
                bool(t["pairedMismatch"]) != bool(t["pairedMismatchReplies"])):
            raise ValueError(("Inconsistent opportunity counts",path,seq))
        if not (0 <= t["pairedMismatchMass"] <= t["pairedEligibleMass"]+1.e-8 <= 1.000001 and
                t["pairedEligibleMass"] <= t["pairedVerifiedMass"]+1.e-8 <= 1.000001):
            raise ValueError(("Invalid measured masses",path,seq))
        results["elapsedMicros"].append(t["pairedAuditMicros"])
        if source!="search" or not t["pairedAuditSearch"]:
            if t["pairedEligible"] or t["pairedMismatch"]:
                raise ValueError(("Nonsearch activation",path,seq))
            continue
        results["searchTurns"]+=1
        results["eligibleTurns"]+=bool(t["pairedEligible"])
        results["mismatchTurns"]+=bool(t["pairedMismatch"])
        for key in ("Eligible","Mismatch"):
            results[key.lower()+"MassSum"]+=t["paired"+key+"Mass"]
        results["coverage"]=[a+b for a,b in zip(results["coverage"],hist)]
        if t["pairedEligible"] and results["first"] is None:
            if t["pairedPreferred"]!=t["move"] or t["pairedPreferred"]==t["pairedAlternative"] or not t["pairedAlternative"]:
                raise ValueError(("Invalid first candidate action pair",path,seq))
            results["first"] = {k:v for k,v in t.items() if k.startswith("paired") or k in ("decision","move")}
            prefix_end=seat+2*(seq-1)
            private=[color, [frame[color] for frame in frames[:prefix_end+1]], expected_moves[:seq-1]]
            results["first"]["privateHistorySHA256"]=hashlib.sha256(json.dumps(private,separators=(",",":")).encode()).hexdigest()
    return results


def summary(rows):
    audits=[r["audit"] for r in rows]
    firsts=[a["first"] for a in audits if a["first"] is not None]
    moves=sum(a["turns"] for a in audits)
    elapsed=sorted(t for a in audits for t in a["elapsedMicros"])
    eligible_turns=sum(a["eligibleTurns"] for a in audits)
    return {
        "games":len(rows),"stockPoints":sum(r["points"] for r in rows),
        "forfeits":sum(r["failedSide"] is not None for r in rows),
        "stockWDL":dict(Counter({label:sum(r["points"]==v for r in rows) for label,v in [("wins",1.),("draws",.5),("losses",0.)]})),
        "firstDecisionNumbers":dict(Counter(t["decision"] for t in firsts)),
        "distinctFirstPrivateHistories":len({t["privateHistorySHA256"] for t in firsts}),
        "distinctFirstNativePrivateHistories":len({t["pairedOwnHistory"] for t in firsts}),
        "minimumRemainingClock":min((min(r["candidateClock"],r["opponentClock"]) for r in rows),default=None),
        "gamesWithEligible":len(firsts),"gamesWithFirstMismatch":sum(bool(t["pairedMismatch"]) for t in firsts),
        "gamesWithAnyMismatch":sum(a["mismatchTurns"]>0 for a in audits),"allTurns":moves,
        "ordinarySearchTurns":sum(a["searchTurns"] for a in audits),"eligibleTurns":eligible_turns,
        "mismatchTurns":sum(a["mismatchTurns"] for a in audits),
        "meanEligiblePriorMassAtFirst":sum(t["pairedEligibleMass"] for t in firsts)/len(firsts) if firsts else None,
        "meanMismatchPriorMassAtFirst":sum(t["pairedMismatchMass"] for t in firsts)/len(firsts) if firsts else None,
        "fallbacks":dict(sum((Counter(a["fallbacks"]) for a in audits),Counter())),
        "meanEligiblePriorMassOnEligibleTurns":sum(a["eligibleMassSum"] for a in audits)/eligible_turns if eligible_turns else None,
        "meanMismatchPriorMassOnEligibleTurns":sum(a["mismatchMassSum"] for a in audits)/eligible_turns if eligible_turns else None,
        "gameCoverageTotals":[sum(a["coverage"][i] for a in audits) for i in range(16)],
        "auditMicroseconds":{"samples":len(elapsed),"total":sum(elapsed),"median":elapsed[len(elapsed)//2] if elapsed else None,
                             "p95":elapsed[int(.95*(len(elapsed)-1))] if elapsed else None,"max":max(elapsed,default=None)}
    }


def grade(rows, pairs):
    slots={(r["pair"],r["color"]):r for r in rows}
    if len(slots)!=len(rows) or set(slots)!={(i,c) for i in range(pairs) for c in ("white","black")}:
        raise ValueError("Incomplete or duplicate paired game ledger")
    full=summary(rows)
    scores=[sum(bool((slots[i,c]["audit"]["first"] or {}).get("pairedMismatch")) for c in ("white","black"))/2
            for i in range(pairs)]
    rng=random.Random(212101)
    draws=sorted(sum(rng.choices(scores,k=pairs))/pairs for _ in range(10000))
    return dict(total=full,byColor={c:summary([r for r in rows if r["color"]==c]) for c in ("white","black")},
                gateMinimumGames=13,primaryRate=full["gamesWithFirstMismatch"]/len(rows),
                openingPaired95=[draws[249],draws[9749]],passed=full["gamesWithFirstMismatch"]>=13)
