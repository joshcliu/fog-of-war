"""Retrospective fit/grade split for routing a complete match to an existing bot."""
from collections import defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys

from benchmarks.v6_opening_search_memory.private_history_coverage import ROOT, FROZEN

CURRENT = "sketch5-v6-opponent-policy-search-2026-11-21-v1"
SIDES = ("white","black")


def split(seeds):
    sortkey=lambda seed:sha256(("seat-specialist-v1"+str(seed)).encode()).hexdigest()
    ordered=sorted(seeds,key=sortkey)
    assert len(ordered)==25
    return set(ordered[:13]), set(ordered[13:])


def enroll():
    panel={}
    for path in sorted((ROOT/"results").glob("sketch5-v6-*-2026-11-21-v*/match-summary.json")):
        study=path.parent
        if study.name==CURRENT:
            continue
        cells=defaultdict(dict)
        for file in study.glob("match/*/spec.json"):
            spec=json.loads(file.read_bytes())
            key=spec["seed"],spec["color"]
            if key in cells[spec["arm"]]:
                raise ValueError("Duplicate game")
            cells[spec["arm"]][key]=file.parent
        base=next((c for c in ("control","current","native") if len(cells.get(c,{}))==50),None)
        if not base: continue
        roster=cells[base]
        seeds={s for s,_ in roster}
        assert {(s,c) for s in seeds for c in SIDES}==roster.keys()
        fit,grade=split(seeds)
        for arm, paths in cells.items():
            if arm==base and arm!="current": continue
            if paths.keys()!=roster.keys(): continue
            dirs=set(paths.values())|set(roster.values())
            ok=True
            pins={}
            for d in dirs:
                spec=json.loads((d/"spec.json").read_bytes())
                receipt=json.loads((d/"receipt.json").read_bytes())
                cmd=receipt["commands"][int(spec["color"]=="white")]
                binary=cmd[cmd.index("--brain")+1] if "--brain" in cmd else ""
                ok &= binary.endswith(FROZEN) and receipt["clock"]==[180,2]
                # Forfeits only determine preregistered infrastructure eligibility.
                score=json.loads((d/"score.json").read_bytes())
                ok &= not bool(score.get("forfeit") or score.get("failedSide"))
                with gzip.open(d/"replay.json.gz","rt") as stream:
                    replay=json.load(stream)
                ok &= not bool(replay.get("failedSide"))
                pins[str(d.relative_to(ROOT))]=sha256((d/"replay.json.gz").read_bytes()).hexdigest()
            if ok:
                panel[(study.name,arm)]=paths,roster,fit,grade,pins
    return panel


def score(directory, expected):
    replay=directory/"replay.json.gz"
    assert sha256(replay.read_bytes()).hexdigest()==expected[str(directory.relative_to(ROOT))]
    with gzip.open(replay,"rt") as stream: game=json.load(stream)
    side=json.loads((directory/"spec.json").read_bytes())["color"]
    return {"1-0":int(side=="white"),"0-1":int(side=="black"),"1/2-1/2":.5}[game["result"]]


def cell(arm, row, side, training):
    paths,base,fit,grade,pins=row
    seeds=sorted(fit if training else grade)
    pts=[score(paths[s,side],pins) for s in seeds]
    refs=pts if arm=="current" else [score(base[s,side],pins) for s in seeds]
    raw=statistics.mean(pts)
    diff=statistics.mean(a-b for a,b in zip(pts,refs))
    return dict(total=sum(pts),reference=sum(refs),rank=raw if arm=="current" else (raw+.5+diff)/2,
                seeds=seeds,points=pts,referencePoints=refs)


def run(out):
    out.mkdir(exist_ok=False)
    panel=enroll()
    ranked={}
    for side in SIDES:
        training=[dict(study=k[0],arm=k[1],**cell(k[1],v,side,True)) for k,v in panel.items()]
        ranked[side]=sorted(training,key=lambda r:(-r["rank"],-r["total"],r["study"],r["arm"]))
    locked=out/"locked.json"
    locked.write_text(json.dumps(dict(rankings=ranked,pins={k[0]+"/"+k[1]:v[-1] for k,v in panel.items()}),
                                 separators=(",",":"),sort_keys=True))
    routes={}
    for side,r in json.loads(locked.read_bytes())["rankings"].items():
        selected=r[0]
        key=selected["study"],selected["arm"]
        routes[side]=dict(study=key[0],arm=key[1],**cell(key[1],panel[key],side,False))
    total=sum(r["total"] for r in routes.values())
    comparator=sum(r["reference"] for r in routes.values())
    result=dict(eligibleArms=len(panel),lockedSha256=sha256(locked.read_bytes()).hexdigest(),routes=routes,
                points=total,reference=comparator,
                passed=total>=16.5 and total>comparator and all(r["total"]>=7 for r in routes.values()))
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(dict(points=total,reference=comparator,passed=result["passed"],
          routes={s:[r["study"],r["arm"],r["total"]] for s,r in routes.items()})))


if __name__=="__main__":
    run(Path(sys.argv[1]))
