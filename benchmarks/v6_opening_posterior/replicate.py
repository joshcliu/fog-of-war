"""Prospectively test the observed White opening effect with a matched control."""
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_phase_clock import matrix,replication

shared=matrix.shared


def read(path):
    return json.loads(path.read_bytes())


def play(plan,dest):
    spec=read(dest/"spec.json")
    active=spec["arm"]=="white-posterior" and spec["color"]=="white"

    def for_seat(_,label,ignored,log):
        side=log.stem
        expected=spec["arm"] if side==spec["color"] else "reserve"
        assert label==expected
        argv=command(plan,"reserve",spec[side+"Seed"],log)
        if side==spec["color"]:
            # The exact same previously qualified challenger is used in both cells.
            argv[argv.index("--brain")+1]=str(ROOT/plan["candidate"]/"brain")
            if active:
                return ["env","FOW_OPENING_POSTERIOR="+str(ROOT/plan["candidate"]/"table.tsv"),*argv]
            return ["env","-u","FOW_OPENING_POSTERIOR",*argv]
        return argv

    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",isolation.PreserveStops),patch.object(population,"command",for_seat):
        population.play(plan,dest)
    result=read(dest/"score.json")
    game=json.loads(gzip.decompress((dest/"replay.json.gz").read_bytes()))
    audit_replay(game,plan["clock"])
    rows=[json.loads(l) for l in gzip.decompress((dest/(spec["color"]+".jsonl.gz")).read_bytes()).splitlines()]
    assert not any(r.get("openingKey",False) for r in rows if not active or r["decision"]>4)
    result["active"]=active
    result["massChanges"]=sum(r.get("openingMassMoved",0)>1e-8 for r in rows)
    result["reweightedTurns"]=[r["decision"] for r in rows if r.get("openingMassMoved",0)>1e-8]
    shared.save(dest/"score.json",result)


def run(plan,path):
    if state()!=1: raise RuntimeError("Use the THP-off Linux launcher")
    for f,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/f)!=pin: raise ValueError("Input changed: "+f)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    tasks=replication.fixtures(plan)
    assert len(tasks)==len({g["id"] for g in tasks})==100
    random.Random(plan["firstSeed"]).shuffle(tasks)
    shared.save(out/"fixtures.json",tasks)
    allocation=shared.hardware(plan["resources"],len(tasks))
    lanes=allocation["lanes"]
    shared.bounded.LANES=lanes
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()

    def worker(spec,lane):
        dest=out/"match"/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if rec["returncode"]: raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1200:])
        return read(dest/"score.json")

    def publish(row):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)

    rows=shared.schedule(tasks,lanes,worker,publish)
    if len(rows)!=len(tasks) or not all(x["ok"] for x in rows): raise RuntimeError("Incomplete/infrastructure failure")
    scores={(r["arm"],r["color"],r["seed"]):r["points"] for r in rows}
    assert len(scores)==100
    seeds=range(plan["firstSeed"],plan["firstSeed"]+25)
    result={}
    for arm in plan["arms"]:
        armrows=[r for r in rows if r["arm"]==arm]
        result[arm]=dict(points=sum(r["points"] for r in armrows),
            wdl=[sum(r["points"]==x for r in armrows) for x in (1,.5,0)],
            byColor={c:sum(scores[arm,c,s] for s in seeds) for c in ("white","black")},
            interval=matrix.interval([(scores[arm,"white",s]+scores[arm,"black",s])/2 for s in seeds]),
            forfeits=sum(bool(r["failedSide"]) for r in armrows),reweightedTurns=sum(r["massChanges"] for r in armrows))
    differences=[scores["white-posterior","white",s]-scores["control","white",s] for s in seeds]
    white=matrix.interval(differences)
    clean=all(v["forfeits"]==0 for v in result.values())
    shared.save(out/"summary.json",dict(arms=result,whiteDifference=white,
        whiteEffectReplicated=clean and white["paired95"][0]>0,
        targetMet=clean and result["white-posterior"]["points"]>=37.5))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,path)

