"""Compare Linux sparring coverage with equal-sized arena samples at identical Black openings."""
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import random
from statistics import mean, median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.policy import PLANS

PLAN=ROOT/"benchmarks/plans/local-v6-opening-field-coverage-2026-11-19.json"


def moves(game):
    frames=game["frames"]
    if len(frames)<6:
        return (),()
    return tuple(f["move"] for f in frames[2:5:2]),tuple(f["move"] for f in frames[1:6:2])


def coverage(supported, weights):
    return sum(w for prefix,w in weights.items() if prefix in supported)


def equal_team(rows,depth):
    by_team=defaultdict(Counter)
    for team,_,response in rows:
        by_team[team][response[:depth]]+=1
    weights=Counter()
    for c in by_team.values():
        total=sum(c.values())*len(by_team)
        weights.update({prefix:n/total for prefix,n in c.items()})
    assert not rows or abs(sum(weights.values())-1)<1e-9
    return weights


def main():
    p=read(PLAN)
    out=ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False)
    seen=set()
    pools=defaultdict(lambda:defaultdict(list))
    by_sequence={moves:arm for arm,moves in PLANS.items()}
    roster=[]
    for name in p["publicManifests"]:
        manifest=read(ROOT/name)
        assert manifest["bothTop20"]
        for entry in manifest["games"]:
            if entry["id"] in seen:
                continue
            seen.add(entry["id"])
            game=read(ROOT/entry["path"])
            black,response=moves(game)
            if black not in by_sequence or "Fogitos" in (game["white"],game["black"]):
                continue
            assert sha(ROOT/entry["path"])==entry["sha256"]
            family="/".join(sorted((game["whitePlayerId"],game["blackPlayerId"])))
            split="development" if int(sha256((p["id"]+family).encode()).hexdigest(),16)%2==0 else "test"
            arm=by_sequence[black]
            pools[arm][split].append((game["whitePlayerId"],game["id"],response))
            roster.append(dict(arm=arm,split=split,white=game["whitePlayerId"],family=family,
                               id=game["id"],response=response,source=entry["sha256"]))
    common=set(r["family"] for r in roster if r["split"]=="development") & set(r["family"] for r in roster if r["split"]=="test")
    assert not common
    study=ROOT/p["openingStudy"]
    paths=sorted((study/"train").glob("*/game.json"))
    assert len(paths)==144 and (study/"selection.json").exists()
    linux=defaultdict(list)
    for path in paths:
        spec=read(path)
        if spec["arm"] not in PLANS:
            continue
        with gzip.open(path.parent/"replay.json.gz","rt") as f:
            black,response=moves(json.load(f))
        if black==PLANS[spec["arm"]]:
            linux[spec["arm"]].append(response)
    report={}
    for arm in PLANS:
        ref=pools[arm]["development"]
        test=pools[arm]["test"]
        n=len(linux[arm])
        teams=len({t for t,_,_ in test})
        res=dict(linuxGames=n,distinctLinuxLines=len(set(linux[arm])),publicDevelopment=len(ref),
                 publicTest=len(test),publicTestTeams=teams,uniqueFieldLines=len({s for _,_,s in test}))
        for depth in (1,3):
            weights=equal_team(test,depth)
            rng=random.Random(7192611)
            own={s[:depth] for s in linux[arm]}
            our=coverage(own,weights)
            samples=[]
            if n and len(ref)>=n and test:
                for _ in range(500):
                    simulated={s[:depth] for _,_,s in rng.sample(ref,n)}
                    samples.append(coverage(simulated,weights))
                samples.sort()
            missing=sorted(((w,s) for s,w in weights.items() if s not in own),reverse=True)
            res[str(depth)]=dict(linuxCoverage=our,fieldReference5th=samples[24] if samples else None,
                    fieldReferenceMedian=median(samples) if samples else None,missing=missing[:5])
        low=res["3"]["fieldReference5th"]
        res["qualifies"]=(teams>=8 and n>=24 and len(ref)>=48 and low is not None and low-res["3"]["linuxCoverage"]>=.15)
        report[arm]=res
    save(out/"roster.json",roster)
    save(out/"linux-lines.json",linux)
    save(out/"summary.json",dict(arms=report,sparringPolicyQualified=any(v["qualifies"] for v in report.values()),
         roster=sha(out/"roster.json"),linux=sha(out/"linux-lines.json"),protocol=sha(PLAN),
         code=sha(Path(__file__)),openingPlan=sha(study/"protocol.json"),manifests={s:sha(ROOT/s) for s in p["publicManifests"]}))
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("Matched field and lab opening coverage"):
        main()
