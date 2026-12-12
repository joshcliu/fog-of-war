"""Match every scored seat to its submitted artifact, action history, referee clock and result."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_sibling_scores import linux
from benchmarks.v6_sibling_scores.continue_matches import verify_files
from benchmarks.v6_survival_exchange.review import first_split
from benchmarks.v6_king_horizon.review import ending
from benchmarks.v6_opportunity_spread.review import read,survey


def audit(folder,plan,spec):
    row=read(folder/"score.json")
    game=read(folder/"replay.json.gz")
    receipt=read(folder/"receipt.json")
    clock=plan["clock" if spec["stage"]=="match" else "safetyClock"]
    assert row["failedSide"]==game.get("failedSide") and row["reason"]==game["reason"]
    assert all(spec[k]==row[k] for k in spec) and receipt["clock"]==clock
    linux.audit_replay(game,clock)
    pts={"1/2-1/2":.5,"1-0":float(spec["color"]=="white"),"0-1":float(spec["color"]=="black")}
    assert pts[game["result"]]==row["points"]
    frames=game["frames"]
    traces={}
    missing=0
    for i,side in enumerate(("white","black")):
        focus=side==spec["color"]
        argv=receipt["commands"][i]
        assert argv[:2]==["env",f"{linux.build.SWITCH}={int(focus and spec['arm']=='singleton')}"]
        for k,v in (("--rounds","0"),("--seed",str(spec[side+"Seed"])),("--role","candidate")):
            assert argv[argv.index(k)+1]==v
        engine=plan["output"]+"/stockfish14" if focus else plan["stockfish"]
        for k,v in (("--engine",engine),("--brain",plan["reserveBrain"])):
            assert argv[argv.index(k)+1].endswith("/"+v)
        assert any(a.endswith("/benchmarks/v5_deadline_reserve/player.py") for a in argv)
        moves=[f["move"] for f in frames[i+1::2]]
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:
            logs=list(map(json.loads,f))
        assert len(moves)-1<=len(logs)<=len(moves)+int(row["failedSide"]==side)
        logs=logs[:len(moves)]
        assert [r["move"] for r in logs]==moves[:len(logs)]
        searched=[r for r in logs if "pmax" in r]
        check=dict(sources=dict(Counter(r["decisionSource"] for r in logs)),policies=len(searched),
                   iterations=sum(r["iterations"] for r in searched),expansions=sum(r["expansions"] for r in searched),
                   searchedSeconds=sum(r["searchSeconds"] for r in searched),missingFinal=len(moves)-len(logs),
                   maxCumulativeEngineCalls=max((r["stockfishCalls"] for r in searched),default=0))
        assert check==row["seats"][side]
        missing+=check["missingFinal"]
        traces[side]=logs
    return row,(frames,traces,row["points"]),missing


def main():
    original=ROOT/"results/sketch5-v6-sibling-scores-2026-11-21-v1"
    match=ROOT/"results/sketch5-v6-sibling-scores-matches-2026-11-21-v1"
    plan=read(original/"protocol.json")
    amendment=read(ROOT/"benchmarks/plans"/(match.name+".json"))
    verify_files(amendment["hashes"]|amendment["safetyPins"])
    pins=read(original/"binaries.json")
    with zipfile.ZipFile(linux.build.RELEASE) as archive:
        for field,member in (("stockfish","bin/stockfish14"),("reserveBrain","bin/brain")):
            assert hashlib.sha256(archive.read(member)).hexdigest()==pins[plan[field]]
    assert linux.shared.sha(original/"stockfish14")==pins[plan["output"]+"/stockfish14"]
    assert linux.shared.sha(linux.build.RELEASE)==linux.build.RELEASE_SHA
    for path,pin in (plan["remoteHashes"]|plan["hashes"]).items():
        if path==plan["stockfish"] and not (ROOT/path).is_file():
            assert pin==pins[path]
        else:assert linux.shared.sha(ROOT/path)==pin,path
    byarm={arm:[] for arm in plan["arms"]}
    paired={}
    reviewed=[]
    summaries={}
    for stage,parent in (("safety",original),("match",match)):
        scores=[]
        for spec in linux.fixtures(plan,stage):
            folder=parent/stage/spec["id"]
            score,game,missing=audit(folder,plan,spec)
            scores.append(score)
            rec=dict(id=spec["id"],stage=stage,arm=spec["arm"],points=score["points"],color=spec["color"],
                     seed=spec["seed"],missingFinalRows=missing,plies=score["plies"])
            if stage=="match":
                rec["ending"]=ending(folder,spec["color"])
                rec["material"]=survey(folder)
                byarm[spec["arm"]].extend(game[1][spec["color"]])
                paired[spec["seed"],spec["color"],spec["arm"]]=game
            reviewed.append(rec)
        summaries[stage]=linux.summarize(plan,stage,scores)
        assert summaries[stage]==read(match/(stage+"-summary.json"))
    metrics={}
    splits=[]
    common=[]
    for arm,rs in byarm.items():
        searched=[r for r in rs if "pmax" in r]
        metrics[arm]={k:median(r[k] for r in searched) for k in ("iterations","expansions","searchSeconds","constructionSeconds","beliefSeconds","replySeconds")}
        metrics[arm]["sources"]=dict(Counter(r["decisionSource"] for r in rs))
        records=[r for r in reviewed if r["stage"]=="match" and r["arm"]==arm]
        losses=[r["ending"] for r in records if r["ending"] and r["ending"]["focalLost"]]
        metrics[arm].update(kingLosses=len(losses),hiddenCapturerLosses=sum(not r["knownFromBefore"] for r in losses),
                  sustainedExchanges=sum(r["material"]["counts"].get("sustained",0) for r in records))
    for seed,side,arm in sorted(paired):
        if arm!="singleton":continue
        a,b=(paired[seed,side,name] for name in ("control","singleton"))
        first=first_split(a,b,side)
        splits.append(dict(seed=seed,color=side,points=[a[2],b[2]],first=first))
        # Include each focal search made on an identical real prefix, even when its move diverges.
        for ply in range(1,min(len(a[0]),len(b[0]))):
            if (ply%2==1)==(side=="white"):
                turn=(ply-1)//2
                if turn<len(a[1][side]) and turn<len(b[1][side]):
                    x,y=a[1][side][turn],b[1][side][turn]
                    if "pmax" in x and "pmax" in y:
                        assert a[0][ply-1][side]==b[0][ply-1][side]
                        common.append(dict(seed=seed,color=side,turn=turn+1,expansionDifference=y["expansions"]-x["expansions"],
                                           iterationDifference=y["iterations"]-x["iterations"],sameMove=x["move"]==y["move"],
                                           positions=[x["positions"],y["positions"]]))
            if a[0][ply]["move"]!=b[0][ply]["move"]:break
    return dict(artifacts=pins,summaries=summaries,metrics=metrics,pairedFirstChoices=splits,
                privatePrefixComparisons=common,games=reviewed)


if __name__=="__main__":
    with linux.compute_slot("Independent sibling scorer match and replay audit"):
        result=main()
        path=ROOT/"results/local-v6-sibling-scores-2026-11-21-v1/linux-games.json"
        with path.open("x") as out:
            json.dump(result,out,indent=2,allow_nan=False)
            out.write("\n")
        print(result["metrics"])
