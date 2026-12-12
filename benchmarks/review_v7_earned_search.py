"""Audit the timing treatment, changed decisions, private board views and complete paired match."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parents[1]
JOB="sketch5-v7-earned-search-400-2026-11-23-v1"
OUT=ROOT/"results"/JOB


def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return json.load(f)


def game(folder, row):
    side=row["color"]
    local=Counter()
    sample=None
    replay=read(folder/"replay.json.gz")
    assert replay["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
    moves=replay["frames"]
    with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
        for t in map(json.loads,f):
            if not t.get("earnedMode"):
                continue
            local["deposits"]+=t["earnedDeposit"]>0
            if not t.get("earnedExtended"):
                continue
            local["totalExtensionCharge"]+=t["earnedDebit"]
            phase="byMove10" if t["decision"]<=10 else "moves11to30" if t["decision"]<=30 else "afterMove30"
            local["extensions_"+phase]+=1
            if t["earnedIntended"]==t["move"]:
                continue
            local["switchedToComparedAlternative" if t["move"]==t["earnedAlternative"] else "switchedToThirdMove"]+=1
            dest=2*t["decision"]-(side=="white")
            assert moves[dest]["move"]==t["move"]
            if sample is None:
                frame=moves[dest-1]
                sample=dict(id=row["id"],opening=row["opening"],color=side,points=row["points"],
                    ply=dest,visibleSquares=64-frame[side].count("?"),privateView=frame[side],
                    move=t["move"],intended=t["earnedIntended"],alternative=t["earnedAlternative"],
                    panelGap=[t["earnedGapA"],t["earnedGapB"]],panelDistinctFresh=t["earnedPanelFresh"],
                    panelDistinctCarried=t["earnedPanelCarried"],directedExpansions=t["earnedDirectedEdges"],
                    freshDirectedExpansions=t["earnedFreshDirectedEdges"],freshRoots=t["freshWorlds"],
                    carriedRoots=t["carriedWorlds"],belief=t["positions"],bank=t["bank"],
                    charged=t["earnedDebit"],outcome=row["reason"],reply=moves[dest+1]["move"] if dest+1<len(moves) else None)
    return local,sample


def compare_prefixes(dirs):
    paired={}
    for f in dirs:
        r=read(f)
        if r["earnedMethod"] in ("gated","directed"):
            paired.setdefault((r["seed"],r["color"]),{})[r["earnedMethod"]]=f.parent
    result=Counter()
    for (_,color),pair in paired.items():
        assert len(pair)==2
        replays=[read(pair[m]/"replay.json.gz")["frames"] for m in ("gated","directed")]
        lookup=[]
        for m in ("gated","directed"):
            path=pair[m]/(color+".jsonl.gz")
            if path.exists():
                with gzip.open(path,"rt") as f:
                    lookup.append({t["decision"]:t for t in map(json.loads,f)})
            else:
                lookup.append({})
        result["games"]+=1
        extended=False
        first_free=True
        for left,right in zip(*replays):
            ply=left["ply"]
            assert right["ply"]==ply
            if ply==0:
                continue
            candidate=bool(ply%2)==(color=="white")
            if candidate:
                turn=(ply+1)//2
                extended|=any(t.get(turn,{}).get("earnedExtended",False) for t in lookup)
                if ply>4 and first_free:
                    first_free=False
                    result["commonPrefixAtFirstFreeCandidateDecision"]+=1
                    result["sameMoveOnFirstCommonFreeCandidateDecision"]+=left["move"]==right["move"]
            if left["move"]!=right["move"]:
                result["differentMove"]+=1
                result["firstDifferenceByCandidate" if candidate else "firstDifferenceByFrozenOpponent"]+=1
                result["firstDifferenceAfterEitherExtension" if extended else "firstDifferenceBeforeEitherExtension"]+=1
                break
        else:
            result["sharedMovePrefixThroughShorterReplay"]+=1
    return dict(result)


def audit():
    result=read(OUT/"result.json")
    assert result["games"]==400
    arms={}
    examples={}
    dirs=sorted((OUT/"match").glob("*/audited.json"))
    assert len(dirs)==400
    for mode in result["arms"]:
        rows=[(f.parent,r) for f in dirs if (r:=read(f))["earnedMethod"]==mode]
        totals=Counter()
        times=[]
        for folder,r in rows:
            usage=r["earnedUsage"]
            spent=usage.get("spentSeconds",0.)
            times.append(spent)
            totals["gamesWithCredit"]+=usage.get("creditSeconds",0.)>0
            totals["gamesWithExtension"]+=usage.get("extendedTurns",0)>0
            totals["gamesWithChangedMove"]+=usage.get("changedTurns",0)>0
            totals["fallbackTurns"]+=r["seats"][r["color"]]["fallbackTurns"]
            totals["searchTurns"]+=r["usage"].get("searches",0)
            if (folder/(r["color"]+".jsonl.gz")).exists():
                extra,sample=game(folder,r)
                totals.update(extra)
                if mode=="directed" and sample and r["points"] in (0,1):
                    examples.setdefault(str(r["points"]),sample)
        assert len(rows)==100
        arms[mode]=dict(**totals,medianSearchAccountSecondsPerGame=median(times),
                        maxSearchAccountSecondsPerGame=max(times),points=result["arms"][mode]["points"])
    return dict(result=str((OUT/"result.json").relative_to(ROOT)),arms=arms,
        matchedGatedAndDirectedTrajectories=compare_prefixes(dirs),
        directedExamples=examples,exampleRule="First decision change in the first lexicographic directed win and loss with a change. Subsequent plays are descriptive, not counterfactuals.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    report=audit()
    with args.output.open("x") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
