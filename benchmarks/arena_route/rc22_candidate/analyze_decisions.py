"""Describe how RC22's private solver could change its action in archived COW forks.

Uses per-decision native receipts and the target seat's stock solver metrics.
Referee boards, hidden opposing observations and outcomes do not enter this analysis.
Output is descriptive; one parent can contribute many correlated decisions.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
import statistics


def summary(values):
    if not values:
        return None
    ordered = sorted(values)
    return dict(count=len(values), median=statistics.median(ordered),
                percentile90=ordered[math.ceil(.9*len(ordered))-1],
                minimum=ordered[0], maximum=ordered[-1])


def move_pattern(stock, paired, independent):
    if paired == independent:
        return "bothStock" if paired == stock else "bothSameNew"
    if paired == stock:
        return "independentOnly"
    if independent == stock:
        return "targetedOnly"
    return "differentNewMoves"


def stock_rows(folder, ended):
    # For completed parents use the stock trace, indexed by its actual seat.
    # An in-flight parent persists an equivalent row when a changed action forks.
    if ended:
        with gzip.open(folder/"prefix.json.gz", "rt") as stream:
            trace = json.load(stream)["trace"]
        side = int(folder.name.endswith("-black"))
        return {row["decision"]:row for row in trace[side::2]}
    return {detail["seq"]:detail["row"] for path in folder.glob("event-*/origin.json")
            for detail in [json.loads(path.read_text())]}


def stock_value_rank(row, p, counts, values):
    if row is None:
        counts["rowPending"] += 1
        return
    if row["move"] != p["stockMove"]:
        raise ValueError("Stock trace and native receipt disagree on the played move")
    counts["withRow"] += 1
    if row.get("kingOverride"):
        # kingValueSearched is the pre-override action's value in this case.
        counts["kingOverrideBeforeWork"] += 1
        return
    if row.get("kingValueSearched") is None:
        counts["noStockUtilityRecorded"] += 1
        return
    a, b = p["moveAValueBefore"], p["moveBValueBefore"]
    v = row["kingValueSearched"]
    move = p["stockMove"]
    for rank, name, utility in ((1,"moveA",a),(2,"moveB",b)):
        if move == p["proposal"][name]:
            # Both native fields copy the very same solver utility vector.
            if abs(v-utility) > 1e-12:
                raise ValueError(("Inconsistent stock utility", rank, v, utility))
            counts[f"rank{rank}"] += 1
            return
    if v > b+1e-12:
        raise ValueError(("Excluded action exceeded second utility", move,v,b))
    counts["outsideWithUtility"] += 1
    counts["outsideAlsoLastPolicyPick"] += row.get("lastMove") == move
    counts["outsideUsesPolicyDraw"] += row.get("pmax") == 0
    values["outsideTopTwo.bestMinusStock"].append(a-v)
    values["outsideTopTwo.secondMinusStock"].append(b-v)
    if move in (row.get("strategy") or {}):
        policy=row["strategy"]
        values["outsideTopTwo.stockPurifiedProbability"].append(policy[move])
        counts["outsideMaxPurifiedProbability"] += policy[move] == max(policy.values())
        counts["outsideSolePurifiedLeader"] += all(policy[move] > prob for a,prob in policy.items() if a != move)
    if v == b:
        counts["outsideExactTieForSecond"] += 1
    elif b-v <= 1e-12:
        counts["outsideWithinEpsilonOfSecond"] += 1
    else:
        counts["outsideStrictlyBelowSecond"] += 1


def explain(path, expected):
    stats = Counter()
    gates = Counter()
    rank = Counter()
    values = defaultdict(list)
    effects = defaultdict(Counter)
    timing = defaultdict(Counter)
    examples = defaultdict(list)
    folders = sorted(path.glob("origin-*-*"))
    closed = 0
    decode_in_progress = []
    for folder in folders:
        if (folder / "error.json").exists():
            raise ValueError(f"Study error in {folder.name}")
        ended = (folder / "result.json").is_file()
        closed += ended
        rows = stock_rows(folder, ended)
        for record in sorted(folder.glob("decision-*.json")):
            try:
                entry = json.loads(record.read_text())
            except json.JSONDecodeError:
                if ended:
                    raise
                decode_in_progress.append(str(record.relative_to(path)))
                continue
            stats["opportunityReceipts"] += 1
            if entry["incomplete"]:
                stats["incomplete"] += 1
                continue
            p = entry["answers"]["paired"]
            i = entry["answers"]["independent"]
            for k in ("stockMove", "proposal", "originKey", "proposalKey", "rootSolverWeight",
                      "rawReplyProbability", "utilityGap", "directEligible", "leverage",
                      "moveAValueBefore", "moveBValueBefore"):
                if p[k] != i[k]:
                    raise ValueError((record, "initial snapshots or proposals differ", k))
            if not (p["updates"] == i["updates"] == 8 and p["published"] == i["published"] == 2):
                raise ValueError((record, "incomplete work billed as complete"))
            if i["directUsed"] or p["directUsed"] != p["directEligible"]:
                raise ValueError((record, "unexpected allocation"))
            stats["complete"] += 1
            direct = p["directUsed"]
            gap, w, q = p["utilityGap"], p["rootSolverWeight"], p["rawReplyProbability"]
            estimate, room = p["leverage"], p["headroom"]
            if abs(estimate - w*q*room) > 1e-10 or direct != (estimate > 1e-12 and estimate+1e-12 >= gap):
                raise ValueError((record, "leverage and admission disagree"))
            stats["positiveNativeReply"] += q > 0
            stats["unopenedShallowParentProxy"] += p["shallowParentProxy"]
            stats["ordinaryActionOutsideTopTwo"] += p["stockMove"] not in (p["proposal"]["moveA"], p["proposal"]["moveB"])
            if p["stockMove"] not in (p["proposal"]["moveA"], p["proposal"]["moveB"]):
                values["outsideTopTwo.rawCombinedPolicyShare"].append(p["policyABefore"]+p["policyBBefore"])
            stats["exactTieBetweenFirstAndSecondUtility"] += gap == 0
            stats["nearNonzeroTieBetweenFirstAndSecond"] += 0 < gap <= 1e-12
            stock_value_rank(rows.get(int(record.stem.split("-")[-1])),p,rank,values)
            group = "admitted" if direct else "ordinaryFallback"
            if direct:
                gates["admitted"] += 1
            elif estimate <= 1e-12:
                gates["bestAtOrBelowEpsilon"] += 1
                for reason, value in (("selectedZeroReach", w), ("selectedZeroProbability", q), ("selectedNoHeadroom", room)):
                    gates[reason] += value == 0
            else:
                gates["bestPositiveBelowGap"] += 1
            for k, v in (("gap", gap), ("leverage", estimate), ("solverWeight", w), ("rawReplyProbability", q), ("headroom", room)):
                values[group + "." + k].append(v)
            if gap > 1e-12:
                values[group+".boundOverGap"].append(estimate/gap)

            pattern = move_pattern(p["stockMove"], p["move"], i["move"])
            effects[group][pattern] += 1
            for cohort, include in (("all",True), ("targetedUsed",direct),
                                    ("targetedVsStockChanged",p["move"] != p["stockMove"]),
                                    ("targetedVsIndependentChanged",p["move"] != i["move"])):
                if include:
                    # Native wall time for the full LABWORK allocation, plus the
                    # supervisor's observed IPC cost. A 0.50 s production bound
                    # is an upper limit; low banks may leave much less time.
                    native = p["workMicros"] / 1_000_000
                    elapsed = entry["workSeconds"]["paired"]
                    values[cohort+".targetedNativeSeconds"].append(native)
                    values[cohort+".targetedIPCSeconds"].append(elapsed)
                    timing[cohort]["complete"] += 1
                    timing[cohort]["nativeOverProductionMax"] += native > .5
                    timing[cohort]["ipcOverProductionMax"] += elapsed > .5
            margins = {name: item["moveAValueAfter"]-item["moveBValueAfter"] for name,item in (("paired",p),("independent",i))}
            values[group+".absBetweenArmGapChange"].append(abs(margins["paired"]-margins["independent"]))
            stats["rankingReversed.paired"] += margins["paired"] < 0
            stats["rankingReversed.independent"] += margins["independent"] < 0
            # An A/B crossing alone does not imply that either is the full
            # policy's selected move or even the best of all actions postwork.
            opposite = (margins["paired"] < 0) != (margins["independent"] < 0)
            stats["topTwoOrderDiffersBetweenArms"] += opposite
            stats["topTwoOrderDiffersButSameFinal"] += opposite and p["move"] == i["move"]
            stats["differentSolverPicks"] += p["solverMove"] != i["solverMove"]
            stats["differentFinalPicks"] += p["move"] != i["move"]
            stats["kingOverride.paired"] += bool(p.get("kingOverride",False))
            stats["kingOverride.independent"] += bool(i.get("kingOverride",False))
            category = pattern if pattern != "bothStock" else group + ".bothStock"
            categories=[category]
            if opposite and p["move"] == i["move"]:
                categories.append("oppositeTopTwoOrderSameFinal")
            # Lexical origin/time order is fixed before looking at results or
            # margin size. Keep up to two per pattern, one from each parent.
            categories=[name for name in categories if len(examples[name]) < 2
                        and all(v["parent"] != folder.name for v in examples[name])]
            if categories:
                e = dict(parent=folder.name, decision=int(record.stem.split("-")[-1]),
                         privateReceipt=str(record.relative_to(path)), proposal=p["proposal"], stock=p["stockMove"],
                         directed=direct, gate=dict(solverWeight=w, nativeReply=q, shallowAction=p["shallowAction"],
                         shallowValue=p["shallowValue"], parentProxy=p["shallowParentProxy"],
                         headroom=room, maxCorrection=estimate, utilityGap=gap),
                         before=dict(values=[p["moveAValueBefore"],p["moveBValueBefore"]],
                                     policy=[p["policyABefore"],p["policyBBefore"]]))
                for name, item in (("paired",p),("independent",i)):
                    e[name] = dict(solver=item["solverMove"], final=item["move"],
                                   values=[item["moveAValueAfter"],item["moveBValueAfter"]],
                                   policy=[item["policyAAfter"],item["policyBAfter"]],
                                   resolved=item["resolvedAfter"], kingOverride=item.get("kingOverride"))
                for name in categories:
                    examples[name].append(e)
    return dict(finalParents=closed, parentFolders=len(folders), expectedParents=expected,
                partial=closed<expected, incompleteWrites=decode_in_progress, decisions=dict(stats),
                highestLeverageWitness=dict(gates), choicesByGate=dict(effects), stockUtilityRank=dict(rank),
                productionMaxReserveSeconds=.5, targetedWallTime=dict(timing),
                distribution={k:summary(v) for k,v in sorted(values.items())}, examples=dict(examples))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Archived lab-build directory, or its parent study directory")
    args=parser.parse_args()
    build=args.path/"lab-build" if (args.path/"lab-build").is_dir() else args.path
    if not build.is_dir():
        parser.error(f"Missing study directory {build}")
    print(json.dumps(explain(build,64), indent=2, sort_keys=True))
