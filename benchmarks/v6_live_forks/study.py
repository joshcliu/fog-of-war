"""Per-family true-state forks with a private, prospectively qualified teacher."""
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_live_forks import build, family


def read(p):
    return json.loads(p.read_text())


def points(outcome,side):
    return .5 if outcome["result"]=="1/2-1/2" else float(outcome["result"]==("1-0","0-1")[side])


def grade(rows):
    eligible=[r for r in rows if r["enrolled"]]
    groups={o:[] for o in ("plain","candidate")}
    total={k:0. for k in ("ordinary","extended","teacher")}
    forfeits={k:[0,0] for k in total}
    for row in rows:
        side=row["spec"]["side"]
        outcomes=({k:row[k] for k in total} if row["enrolled"] else {k:row["early"] for k in total})
        # A pending prefix is a declared abstention. Count in intention-to-test
        # differences as zero, but no unplayed absolute points may be invented.
        for k,o in outcomes.items():
            if o:
                total[k]+=points(o,side)
                if o["failedSide"]:forfeits[k][int(o["failedSide"]!=("white","black")[side])]+=1
        gain=points(outcomes["teacher"],side)-points(outcomes["extended"],side) if outcomes["extended"] else 0.
        groups[row["spec"]["opponent"]].append(gain)
    rng=random.Random(26011203)
    samples=[]
    for _ in range(6000):
        sample=[rng.choice(group) for group in groups.values() for _ in group]
        samples.append(sum(sample)/len(sample))
    samples.sort()
    return dict(families=len(rows),enrolled=len(eligible),earlyTerminal=sum(bool(r.get("early")) for r in rows),
                unscoredBusy=sum(not r["enrolled"] and not r.get("early") for r in rows),points=total,
                changed=sum(r.get("changed",False) for r in eligible),forfeitsOwnAndOpponent=forfeits,
                pairedGainByOpponent={k:sum(g) for k,g in groups.items()},meanGainInterval=[samples[150],samples[5849]])


def run(path):
    p=read(path);out=ROOT/p["output"]
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    build.build(out)
    shared.save(out/"build.json",dict(compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
                                     binary=shared.sha(out/"brain"),sources={f.name:shared.sha(f) for f in (out/"sources").iterdir()}))
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    def one(spec,lane):
        d=out/spec["stage"]/str(spec["seed"]);d.mkdir(parents=True,exist_ok=False)
        shared.save(d/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2400)
        if rc["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
        return read(d/"result.json")
    def publish(r):
        with (out/"closed.jsonl").open("a") as f:print(json.dumps(r),file=f)
        print(r.get("spec"),r.get("error",""),flush=True)
    def stage(name):
        specs=[s for s in p["families"] if s["stage"]==name]
        if any((out/name/str(s["seed"])/"result.json").exists() for s in specs):
            raise RuntimeError("attempted repeat stage")
        rows=shared.schedule(specs,alloc["lanes"],one,publish)
        assert len(rows)==len(specs) and all(r["ok"] for r in rows)
        return rows
    stage("calibration")
    rows=stage("pilot")
    pilot=grade(rows);shared.save(out/"pilot.json",pilot)
    if pilot["changed"]<2 or pilot["enrolled"]<12:
        shared.save(out/"summary.json",dict(status="insufficient pilot coverage or distinct decisions",pilot=pilot))
        return
    holdout=grade(stage("validation"))
    passed=min(holdout["pairedGainByOpponent"].values())>0 and holdout["meanGainInterval"][0]>0 and not holdout["forfeitsOwnAndOpponent"]["teacher"][0]
    shared.save(out/"summary.json",dict(status="completed",pilot=pilot,validation=holdout,passed=passed))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==3:
        d=Path(sys.argv[2]);shared.save(d/"result.json",family.run(read(path),read(d/"spec.json"),d))
    else:
        with compute_slot("v6 live-state matched continuation forks"):
            run(path)
