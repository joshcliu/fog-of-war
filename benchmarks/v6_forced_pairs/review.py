"""Independently reconstruct the archived intervention, private inputs, clocks and outcomes."""
import gzip
import json
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_forced_pairs.family import opening_key
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.study import points


def read(path):return json.loads(path.read_text())


def replay(path):
    with gzip.open(path,"rt") as stream:return json.load(stream)


def review(study):
    official=read(study/"summary.json")
    plan=read(study/"protocol.json")
    rows=[];failed=Counter();missing=[];starts=set()
    completed=Counter();sum_points=Counter();skips=Counter();checked=0
    for spec in plan["slots"]:
        stage=spec["stage"];d=study/stage/spec["id"]
        result=read(d/"result.json")
        assert spec==result["spec"] and result["ok"]
        records=read(d/"enrollment.json")
        skips.update([r["reason"] for r in records if "reason" in r])
        if not result["enrolled"]:
            missing.append(spec["id"]);continue
        z=read(d/"decision.json");p=replay(d/"prefix.json.gz")
        side=spec["side"];color=("white","black")[side];ply=z["ply"]
        assert ply==len(p["trace"]) and z["clocks"]==p["endClocks"]
        key=opening_key([r["move"] for r in p["trace"]])
        assert key not in starts and key not in plan["excludedOpenings"] and key==result["opening"]
        starts.add(key)
        assert z["ownMoves"]==[r["move"] for r in p["trace"][side::2]]
        assert [v for v in z["privateWire"] if len(v)==64]==[f[color] for f in p["frames"]]
        assert len(z["weightedSearchRoots"])==z["row"]["rootWorlds"]
        board=live.referee.FowBoard()
        for r in p["trace"]:board.push(board.parse_uci(r["move"]))
        legal={m.uci() for m in live.referee.fow_moves(board)}
        a=z["row"]["move"];b=z["row"]["pairAlternative"]
        assert a!=b and {a,b}<=legal
        samples=[]
        for i,seed in enumerate(spec["futureSeeds"]):
            pair=read(d/f"pair-{i}.json");arms=pair["arms"];paired={}
            assert pair["seed"] == seed
            assert arms["a"]["probes"]==arms["b"]["probes"]
            assert arms["a"]["startClocks"]==arms["b"]["startClocks"]==z["clocks"]
            for seat in (0,1):assert arms["a"]["snapshot"][seat]["workers"]==arms["b"]["snapshot"][seat]["workers"]
            for arm,m in (("a",a),("b",a if stage=="control" else b)):
                g=replay(d/f"r{i}-{arm}.json.gz");o=g["outcome"]
                assert arms[arm]["outcome"]==o==result["pairs"][i][arm]
                assert pair["actions"][arm]==m==g["trace"][ply]["move"]
                assert arms[arm]["snapshot"][side]["actual"]==m
                assert g["frames"][:ply+1]==p["frames"] and g["trace"][:ply]==p["trace"]
                assert abs(g["frames"][ply+1]["clocks"][side]-z["clocks"][side]-2)<2e-6
                audit_frames(dict(frames=g["frames"],**o),800)
                for r,f in zip(g["trace"],g["frames"][1:],strict=True):
                    assert r["move"]==f["move"]
                value=points(o,side);paired[arm]=value
                completed[(stage,arm)]+=1;sum_points[(stage,arm)]+=value
                if o["failedSide"]:
                    failed[(stage,arm,"actor" if o["failedSide"]==color else "opponent",o["reason"])]+=1
                checked+=len(g["trace"])
            samples.append(paired)
        rows.append(dict(id=spec["id"],stage=stage,side=side,opponent=spec["opponent"],opening=key,ply=ply,
                         native=a,alternative=b,privateObservation=p["frames"][-1][color],positions=z["row"].get("positions"),
                         returns=samples,delta=[r["b"]-r["a"] for r in samples]))
    focal=[r for r in rows if r["stage"]=="pilot"]
    switch=[r for r in focal if sum(r["delta"][:2])>0]
    gains=sum(sum(r["delta"][2:])/2 for r in switch)
    assert len(switch)==official["switchByFirstTwo"] and abs(gains/len(focal)-official["pairedHeldOutGain"])<1e-12
    assert sorted(missing)==sorted(official["unfilled"])
    for (s,a),v in sum_points.items():assert v==official["points"][s+"/"+a]
    # A post-hoc check for useful variation across positions. A constant policy
    # is selected on other families only. Both fold directions are evaluated.
    overall_delta = sum(sum(r["delta"]) for r in focal)
    cross_gain = 0.
    selected_families = 0
    for r in focal:
        delta = r["delta"]
        fixed_alt = overall_delta - sum(delta) > 0.
        selections = []
        for fitting, testing in ((delta[:2],delta[2:]),(delta[2:],delta[:2])):
            use_alt = sum(fitting) > 0.
            selections.append(use_alt)
            cross_gain += (int(use_alt)-int(fixed_alt))*sum(testing)/4.
        selected_families += int(selections[0] == selections[1])
    context = dict(meanVsOtherFamilyConstant=cross_gain/len(focal),
                   splitHalvesAgree=selected_families, eligible=len(focal))
    return dict(replayedPlies=checked,distinctOpenings=len(starts),branchCounts={"/".join(k):v for k,v in completed.items()},
                scores={"/".join(k):v for k,v in sum_points.items()},forfeits={"/".join(k):v for k,v in failed.items()},
                exploratoryCrossfit=context,prefixSkips=skips,unenrolled=missing,switches=len(switch),heldOutSum=gains,
                switchOutcomes=dict(Counter("better" if sum(r["delta"][2:])>0 else "worse" if sum(r["delta"][2:])<0 else "tie" for r in switch)),
                heldOutSumByOpponent={op:sum(sum(r["delta"][2:])/2 for r in switch if r["opponent"]==op)
                                     for op in {r["opponent"] for r in focal}},perOrigin=rows)


if __name__=="__main__":
    path=Path(sys.argv[1]);out=Path(sys.argv[2])
    if out.exists():raise FileExistsError(out)
    report=review(path)
    with out.open("x") as f:json.dump(report,f,indent=2)
    print({k:v for k,v in report.items() if k!="perOrigin"})
