"""Reconcile color-swapped matches, frozen commands and actual decisions."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_survival_exchange import study
from benchmarks.v6_king_horizon.review import ending
from benchmarks.v6_opportunity_spread.review import survey, read


def inspect(folder, spec, plan):
    score, game = read(folder/"score.json"), read(folder/"replay.json.gz")
    normal = spec["stage"]=="match"
    clock = plan["clock" if normal else "safetyClock"]
    study.audit_replay(game,clock)
    assert all(score[k]==v for k,v in spec.items()) and score["failedSide"]==game.get("failedSide")
    points = {"1-0":float(spec["color"]=="white"),"0-1":float(spec["color"]=="black"),"1/2-1/2":.5}
    assert points[game["result"]]==score["points"] and score["reason"]==game["reason"]
    receipt = read(folder/"receipt.json")
    assert receipt["clock"]==clock
    histories={}
    for side,index in (("white",0),("black",1)):
        focal = side==spec["color"]
        flags=study.build.flags(spec["arm"] if focal else "control")
        argv=receipt["commands"][index]
        assert argv[:3]==["env",*[f"{k}={v}" for k,v in flags.items()]]
        for key,expected in (("--seed",str(spec[side+"Seed"])),("--rounds","0"),("--role","candidate")):
            assert argv[argv.index(key)+1]==expected
        for arg,relative in (("--engine",plan["stockfish"]),("--brain",plan["output"]+"/brain" if focal else plan["reserveBrain"])):
            assert argv[argv.index(arg)+1].endswith("/"+relative)
        moves=[f["move"] for f in game["frames"][index+1::2]]
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as src:
            raw=list(map(json.loads,src))
        assert len(moves)-1<=len(raw)<=len(moves)+int(score["failedSide"]==side)
        rows=raw[:len(moves)]
        assert [r["move"] for r in rows]==moves[:len(rows)]
        policies=[r for r in rows if "pmax" in r]
        for row in policies:
            study.build.verify(row,focal,spec["arm"])
        assert score["seats"][side]==dict(sources=dict(Counter(r["decisionSource"] for r in rows)),
                policies=len(policies), iterations=sum(r["iterations"] for r in policies),
                horizon=sum(r.get("horizonLeaves",0) for r in policies), exchange=sum(r.get("exchangeChanges",0) for r in policies),
                missingFinal=len(moves)-len(rows))
        histories[side]=rows
    evidence=dict(id=spec["id"],score=score["points"],seed=spec["seed"],color=spec["color"],arm=spec["arm"],
                  ending=ending(folder,spec["color"]), material=survey(folder)) if normal else {}
    return score,game["frames"],histories,evidence


def first_split(a,b,color):
    for ply,(x,y) in enumerate(zip(a[0][1:],b[0][1:]),1):
        if x["move"]==y["move"]:
            continue
        side=study.SIDES[(ply-1)%2]
        assert a[0][ply-1][side]==b[0][ply-1][side]
        rows=[g[1][side] for g in (a,b)]
        idx=(ply-1)//2
        details=[{k:r[idx][k] for k in ("bank","iterations","positions","rootWorlds","decisionSource",
                     "exchangeChanges","horizonLeaves","horizonMeanAdjustment") if k in r[idx]} if idx<len(r) else {}
                 for r in rows]
        return dict(ply=ply,side=side,focal=side==color,moves=[x["move"],y["move"]],telemetry=details)
    return None


def main(folder):
    plan=read(folder/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    used_package = not (ROOT / plan["stockfish"]).is_file()
    def artifact_sha(path):
        if path == plan["stockfish"] and used_package:
            with zipfile.ZipFile(ROOT/"dist/fogitos-deadline-reserve-rc1.zip") as archive:
                return hashlib.sha256(archive.read("bin/stockfish14")).hexdigest()
        return study.shared.sha(ROOT/path)
    for path,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        assert artifact_sha(path)==pin,path
    manifest=read(folder/"build.json")
    for name,pin in manifest["sources"].items():
        assert study.shared.sha(folder/"sources"/name)==pin
    for path,pin in manifest["binaries"].items():
        assert artifact_sha(path)==pin,path
    cases, stages, matches, metrics = [], {}, {}, {a:[] for a in plan["arms"]}
    for stage in ("safety","match"):
        scores=[]
        for spec in study.fixtures(plan,stage):
            score,frames,rows,evidence=inspect(folder/stage/spec["id"],spec,plan)
            scores.append(score)
            if stage=="match":
                cases.append(evidence)
                key=(spec["seed"],spec["color"],spec["arm"])
                assert key not in matches
                matches[key]=(frames,rows,score["points"])
                metrics[spec["arm"]].extend(r for r in rows[spec["color"]] if "pmax" in r)
        stages[stage]=study.summary(plan,stage,scores)
        assert stages[stage]==read(folder/(stage+"-summary.json"))
    comparisons={}
    for arm in ("control","horizon","exchange"):
        pairs=[]
        for (seed,color,key),b in sorted(matches.items()):
            if key!="combined":
                continue
            a=matches[seed,color,arm]
            pairs.append(dict(seed=seed,color=color,points=[a[2],b[2]],first=first_split(a,b,color)))
        comparisons[arm]=pairs
    panels={}
    for arm,rows in metrics.items():
        these=[c for c in cases if c["arm"]==arm]
        losses=[c["ending"] for c in these if c["ending"] and c["ending"]["focalLost"]]
        panels[arm]=dict(searched=len(rows),medianIterations=median(r["iterations"] for r in rows),
                         medianSeconds=median(r["replySeconds"] for r in rows),kingLosses=len(losses),
                         allCapturersHidden=sum(not r["knownFromBefore"] for r in losses),
                         medianLosingMaterial=median(r["materialBefore"] for r in losses) if losses else None,
                         sustainedMaterialErrors=sum(c["material"]["counts"].get("sustained",0) for c in these))
    engine_copy = "dist/fogitos-deadline-reserve-rc1.zip!bin/stockfish14" if used_package else plan["stockfish"]
    return dict(stages=stages,panels=panels,comparisons=comparisons,cases=cases,verifiedStockfish=engine_copy)


if __name__=="__main__":
    with compute_slot("Audit the four-way V6 survival/exchange experiment"):
        result=main(Path(sys.argv[1]))
        with Path(sys.argv[2]).open("x") as out:
            json.dump(result,out,indent=2,allow_nan=False)
            out.write("\n")
        print(result["panels"])
