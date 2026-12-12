"""Recount the two solver-speed panels from referee frames and CPU receipts."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch
from zipfile import ZipFile
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_fused_solver.games import command
from benchmarks.rc1_population import review as population
from benchmarks.paper_clock.study import sha,save,stats
from benchmarks.v5_deadline_reserve.study import read


def expected(p,role,seed,log):
    return [str(ROOT/p["python"]) if x==sys.executable else x for x in command(p,role,seed,log)]


def review(out):
    p=read(out/"protocol.json")
    assert p==read(ROOT/"benchmarks/plans"/(out.name+".json"))
    for k,digest in p["hashes"].items():assert sha(ROOT/k)==digest,k
    for k,digest in p["remoteHashes"].items():
        if (ROOT/k).is_file():assert sha(ROOT/k)==digest,k
    with ZipFile(ROOT/"dist/fogitos-deadline-reserve-rc1.zip") as archive:
        assert sha256(archive.read("bin/stockfish14")).hexdigest()==p["remoteHashes"][p["stockfish"]]
    p["python"]=".build/misty-system-allocator-v1/venv/bin/python"
    build=read(out/"build.json")
    assert sha(out/"brain")==build["binary"]
    assert all(sha(out/"sources"/f)==v for f,v in build["sources"].items())
    q=read(out/"qualification.json")
    assert q["deadline"]["resumedMove"] and len(q["identicalFrontiers"])==6
    assert q["parity"]["reserve-False"]==q["parity"]["candidate-False"]==q["parity"]["candidate-True"]
    for file in p["fixtures"]:
        for kind in ("policy","state","transient"):
            digest=q["identicalFrontiers"][file+"-"+kind]
            for mode in ("parent","fused"):
                assert sha(out/(Path(file).stem+"-"+mode+"."+kind))==digest
    lanes=set(map(tuple,read(out/"allocation.json")["lanes"]))
    assert all(len(l)==4 for l in lanes) and len(set().union(*lanes))==4*len(lanes)
    rows=list(map(json.loads,(out/"completed.jsonl").read_text().splitlines()))
    games=[];safety=[];medians={}
    with patch.object(population,"command",expected):
        for row in rows:
            stage=row["stage"]; d=out/stage/row["id"]
            assert read(d/"game.json")==row
            game=population.audit_game(d,p,lanes)
            assert all(game[k]==row[k] for k in ("id","points","failedSide","color","reason","seed"))
            (games if stage=="match" else safety).append(game)
            for side in population.SIDES:
                role="candidate" if side==row["color"] else row["opponent"]
                with gzip.open(d/(side+".jsonl.gz"),"rt") as f: all_moves=list(map(json.loads,f))
                found=[m for m in all_moves if m.get("decisionSource","search")=="search"]
                assert all(bool(m.get("fusedSolver"))==(role=="candidate") for m in found)
                work=row["work"][side]
                assert [len(found),sum(m["iterations"] for m in found),sum(m["expansions"] for m in found)]==[work[k] for k in ("moves","iterations","expansions")]
                if stage=="match" and found:
                    metrics=medians.setdefault((row["opponent"],role),{})
                    for k in ("iterations","expansions","constructionSeconds","searchSeconds","rootWorlds","infosets"):
                        metrics.setdefault(k,[]).append(median(m[k] for m in found))
    assert len(safety)==4 and all(not g["failedSide"] for g in safety)
    assert len(games)==100 and len(set(g["id"] for g in games))==100
    panels={}
    for op in ("reserve","frozen"):
        group=[g for g in games if g["opponent"]==op]
        assert {(g["seed"],g["color"]) for g in group}=={(s,c) for s in range(p["firstSeed"],p["firstSeed"]+25) for c in population.SIDES}
        board=[g for g in group if not g["failedSide"]]
        panels[op]=dict(**stats(group),wdl=[sum(g["points"]==v for g in group) for v in (1,.5,0)],
            ownForfeits=sum(g["failedSide"]==g["color"] for g in group),onBoardGames=len(board),onBoardPoints=sum(g["points"] for g in board))
        assert panels[op]==read(out/"summary.json")[op]
    qualified=panels["reserve"]["points"]>=28 and panels["reserve"]["paired95"][0]>.5 and panels["frozen"]["points"]>=30 and all(v["ownForfeits"]==0 and v["onBoardPoints"]>v["onBoardGames"]/2 for v in panels.values())
    assert read(out/"summary.json")["advance"]==qualified
    aggregate={op+"-"+role:{k:median(v) for k,v in by_metric.items()} for (op,role),by_metric in medians.items()}
    report=dict(advance=qualified,panels=panels,medianOfGameMedians=aggregate,safetyVerified=len(safety),
        fullGames=len(games),lanes=len(lanes),candidate=build["binary"],games=games)
    save(ROOT/"results/local-rc1-fused-solver-review-2026-11-19.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="games"}))


if __name__=="__main__":
    review(Path(sys.argv[1]).resolve())
