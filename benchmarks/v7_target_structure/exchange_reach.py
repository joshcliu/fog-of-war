"""Measure how many points even a perfect capture-triggered intervention could change."""
from collections import Counter
from pathlib import Path
import sys

from benchmarks.v7_target_structure import exchange_build as native
from benchmarks.v7_target_structure import standby_opportunity as archive

ROOT = archive.ROOT
ID = "local-v7-exchange-activation-ceiling-2026-11-27-v1"
PLAN, OUT = ROOT/"benchmarks/plans"/(ID+".json"), ROOT/"results"/ID
read, write, digest = archive.read, archive.archive.write, archive.archive.digest


def register():
    files = [Path(__file__).resolve(), archive.archive.OUTPUT, Path(archive.__file__),
             Path(archive.archive.__file__), native.PLAN, native.HERE/"exchange_search.hpp",
             ROOT/"dist/fogitos-v7-tactical32.zip"]
    write(PLAN,dict(id=ID,pins={str(p.relative_to(ROOT)):digest(p) for p in files},
        population="All 600 previously sealed 180+2 Linux v7 self-play games, both seats. Verify the archive hashes, move alignment and original command identities from the registered source. Keep repeated openings together in the existing standby assessment split.",
        rules="On accepted nonprescribed turns count an opportunity when the actor just saw one of its pieces captured, its released search produced a move, positions is between 1 and 64 inclusive, and overflowUpdates is zero. Allow every such turn the benefit of the doubt about private halfmove clocks and computation. Mark unobserved, deadline, or incomplete primary telemetry as unknown on capture turns. Show a separate relaxed bound that includes those. For diagnosis, also count any capture with unlimited support, and small exact beliefs on turns without the capture restriction.",
        decision="Award a full terminal point to every seat ever reaching a qualifying turn and retain the actual result for all other seats. Compare this deliberately optimistic same-path score with 85%. A ceiling below target even with unknowns rules out the specialist alone under unchanged pre-trigger decisions. If the ceiling reaches 85%, report how many of its available points a real intervention must convert to reach target. This is opportunity accounting; no wins are claimed."))


def seats(folder, pins):
    for name in ("spec.json","replay.json.gz","white.jsonl.gz","black.jsonl.gz"):
        file = folder/name
        assert digest(file) == pins[str(file.relative_to(ROOT))]
    spec = read(folder/"spec.json")
    assert spec["arm"]==spec["opponent"]=="v7"
    g, logs = archive.archive.read_arm(folder)
    assert not g.get("failedSide")
    frames=g["frames"]
    assert spec["opening"]==[f["move"] for f in frames[1:1+len(spec["opening"])]]
    for side, color in enumerate(archive.SIDES):
        own=str.isupper if side==0 else str.islower
        phases={}
        qualifies=0
        for seq, row in enumerate(logs[side]):
            ply=seq*2+side
            if ply<max(1,len(spec["opening"])):
                continue
            before, now=(frames[p][color] for p in (ply-1,ply))
            lost=sum(map(own,before))-sum(map(own,now))
            assert lost in (0,1)
            if row:
                assert row["decisionSource"]!="prefix"
            available=row.get("decisionSource")=="search" and "positions" in row and "overflowUpdates" in row
            small=available and 0<row["positions"]<=64 and row["overflowUpdates"]==0
            if small: phases.setdefault("smallBelief",seq+1)
            if lost:
                phases.setdefault("anyCapture",seq+1)
                if small:
                    phases.setdefault("eligible",seq+1)
                    qualifies+=1
                if small or not available: phases.setdefault("includingUnknown",seq+1)
        points=.5 if g["result"]=="1/2-1/2" else float(g["result"]==("1-0","0-1")[side])
        yield dict(id=folder.name,color=color,points=points,assessment=archive.is_test(archive.split_key(spec)),
                   firstTurn=phases,eligibleTurns=qualifies)


def summarize(rows):
    n=len(rows)
    base=sum(r["points"] for r in rows)
    result={}
    for name in ("eligible","includingUnknown","anyCapture","smallBelief"):
        reached=[r for r in rows if name in r["firstTurn"]]
        available=sum(1-r["points"] for r in reached)
        result[name]=dict(seats=len(reached),wdl=Counter({key:sum(r["points"]==v for r in reached)
            for key,v in (("win",1.),("draw",.5),("loss",0.))}),availablePoints=available,
            optimisticPoints=base+available,optimisticRate=(base+available)/n,
            requiredConversion=(.85*n-base)/available if available else None)
    return dict(seats=n,ordinaryPoints=base,eligibleTurns=sum(r["eligibleTurns"] for r in rows),rules=result)


def run():
    p=read(PLAN)
    assert all(digest(ROOT/f)==d for f,d in p["pins"].items())
    base=read(archive.archive.OUTPUT)
    folders=sorted((ROOT/f).parent for f in base["pins"] if f.endswith("/spec.json"))
    assert len(set(folders))==len(folders)==600 and base["release"]==digest(ROOT/"dist/fogitos-v7-tactical32.zip")
    OUT.mkdir()
    try:
        rows=[seat for folder in folders for seat in seats(folder,base["pins"])]
        assert len(rows)==1200 and sum(r["points"] for r in rows)==600
        write(OUT/"seats.json",rows)
        write(OUT/"result.json",dict(protocol=digest(PLAN),seats=digest(OUT/"seats.json"),full=summarize(rows),
            assessment=summarize([r for r in rows if r["assessment"]]),
            byColor={s:summarize([r for r in rows if r["color"]==s]) for s in archive.SIDES}))
    except BaseException as exc:
        write(OUT/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    if sys.argv[1:]==["register"]: register()
    elif not sys.argv[1:]: run()
    else: raise SystemExit("use register or no arguments")
