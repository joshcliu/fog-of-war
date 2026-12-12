"""Fresh direct matches for the frozen opening clock and two equal-budget schedules."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import opening_credit_field as field
from benchmarks.v7_opening_clocks import scheduled_forks, horizon50

bank, jobs = field.bank, field.match_jobs
read, save, digest = field.read, field.save, field.digest
DOSES = {"scheduled": 2, "short": 1, "long": 4}


def specs(p, stage):
    result = []
    for arm in DOSES:
        for i in range(1 if stage == "safety" else p["pairs"][arm]):
            seed = p["safetySeed" if stage == "safety" else "firstSeed"] + i
            for color in field.COLORS:
                result.append(dict(id=f"v7-{seed}-{color}-{arm}", stage=stage, seed=seed, color=color,
                                   opponent="v7", arm=arm, workers=0, whiteSeed=seed+1000000*(i%2),
                                   blackSeed=seed+1000000*(1-i%2)))
    return result


def prepare(p, out):
    parent = ROOT/p["parent"]
    frozen = read(parent/"build.json")
    for name, h in frozen["sources"].items():
        assert digest(parent/"sources"/name) == h, name
    for name, key in (("brain", "brain"), ("player.py", "supervisor")):
        assert digest(parent/name) == frozen[key]
        shutil.copy2(parent/name, out/name)
    built = {"scheduled": frozen["brain"]}
    for arm in ("short", "long"):
        dose = DOSES[arm]
        src = out/(arm+"-sources")
        shutil.copytree(parent/"sources", src)
        header = src/"opening_credit.hpp"
        text = replace(header.read_text(), "12, (turn - 3) / 2", f"{24//dose}, 1 + (turn - 5) / {dose}")
        text = replace(text, "1.1 * loop + 2.", f"1.1 * loop + {dose}.")
        header.write_text(replace(text, "return 2. / 1.1;", f"return {dose}. / 1.1;"))
        subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",out/arm],check=True)
        built[arm] = digest(out/arm)
    save(out/"build.json",dict(binaries=built, supervisor=frozen["supervisor"],
                               compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
                               parent=p["parent"], changedHeaders={a:digest(out/(a+"-sources")/"opening_credit.hpp")
                                                                  for a in ("short","long")}))


def audit_variant(rows, arm):
    if arm == "scheduled":
        return field_original_audit(rows, arm)
    dose = DOSES[arm]
    used = unknown = quiet = 0
    grants = []
    search = belief = 0.
    for turn, row in enumerate(rows, 1):
        assert row["decision"] == turn
        completed = row["decisionSource"] == "search"
        assert ("creditGranted" in row) == completed
        if completed:
            search += row["searchSeconds"]
            belief += row["beliefSeconds"]
            before = row["creditUsed"] - int(row["creditGranted"])
            assert used <= before <= used + unknown and row["creditPreviousQuiet"] == quiet
            loop = max(.001, min(1.,max(.01,(row["bank"]-row["beliefSeconds"]-.5)/2))-row["samplerSeconds"])
            assert abs(loop-row["creditBaseLoop"]) < .0001
            cost = .25 + 1.1*loop + dose
            expected = (5 <= turn <= 30 and before < min(24//dose, 1+(turn-5)//dose)
                        and row["bank"]-row["beliefSeconds"]-row["constructionSeconds"]-cost >= 90
                        and row["creditHeadroom"] > cost)
            assert expected == row["creditAffordable"] == row["creditGranted"] and not row["creditWithheld"]
            if expected:
                grants.append(turn)
            used, unknown = row["creditUsed"], 0
            assert used <= 24//dose
        elif 5 <= turn <= 30 and row["decisionSource"] != "empty":
            unknown += 1
        quiet = min(quiet+1,2) if completed and row["beliefSeconds"] <= 2 else 0
    return dict(grants=grants,deferred=[],measuredSearchSeconds=search,measuredBeliefSeconds=belief)


field_original_audit = field.read_allocations


def play(p, dest):
    original = field.launch
    def launch(plan, spec, focal, seed, log):
        if not focal or spec["arm"] == "scheduled":
            return original(plan,spec,focal,seed,log)
        cmd = field.candidate_args(plan,log,seed,"scheduled")
        cmd[cmd.index("--brain")+1] = str(ROOT/plan["output"]/spec["arm"])
        return cmd
    with patch.object(field,"launch",launch), patch.object(field,"read_allocations",audit_variant):
        field.play(p,dest)


def interval(values):
    rng = random.Random(269501)
    samples = sorted(mean(rng.choices(values,k=len(values))) for _ in range(5000))
    return [samples[124],samples[4874]]


def summarize(p, stage, rows):
    registered = {spec["id"]:spec for spec in specs(p,stage)}
    assert len(registered) == len(rows) == len({r["id"] for r in rows})
    points, summary = {}, {}
    for arm in DOSES:
        cell = [r for r in rows if r["arm"] == arm]
        for row in cell:
            assert all(row[k] == v for k,v in registered[row["id"]].items())
        points[arm] = {(r["seed"],r["color"]):r["points"] for r in cell}
        seeds = sorted({r["seed"] for r in cell})
        scores = [mean(points[arm][s,c] for c in field.COLORS) for s in seeds]
        summary[arm]=dict(games=len(cell), points=sum(r["points"] for r in cell), paired95=interval(scores),
                          wdl=[sum(r["points"]==v for r in cell) for v in (1,.5,0)],
                          forfeits=[r["id"] for r in cell if r["forfeit"]],
                          byColor={c:sum(r["points"] for r in cell if r["color"]==c) for c in field.COLORS},
                          grants=sum(len(r["grants"]) for r in cell))
        if arm != "scheduled":
            diffs=[mean(points[arm][s,c]-points["scheduled"][s,c] for c in field.COLORS) for s in seeds]
            summary[arm].update(gainOverScheduled=mean(diffs),gainPaired95=interval(diffs))
    if stage == "safety":
        passed = all(not v["forfeits"] for v in summary.values()) and all(r["grants"] for r in rows)
        return dict(scores=summary,passed=passed)
    primary = summary["scheduled"]
    qualified = primary["points"] >= 120 and primary["paired95"][0] > .5 and not primary["forfeits"]
    eligible = [a for a in ("short","long") if summary[a]["points"] >= 15 and not summary[a]["forfeits"]
                and summary[a]["gainOverScheduled"] > 0]
    best = max(eligible,key=lambda a:(summary[a]["points"],summary[a]["gainOverScheduled"],a=="short"),default=None)
    return dict(scores=summary,primaryQualified=qualified,exploratoryCandidateForFreshTest=best)


def run(p, path):
    assert bank.state()==1
    for name,h in (p["remoteHashes"]|p["hashes"]).items():
        assert digest(ROOT/name) == h, name
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    prepare(p,out)
    resources=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=bank.shared.bounded.LANES=resources["lanes"]
    save(out/"allocation.json",resources)
    def check(i):
        dest=out/"isolation"/str(i)
        dest.mkdir(parents=True)
        result=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--lane",dest],
                                              dest/"worker",i,timeout=120)
        return result["returncode"]==0
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        passed=list(pool.map(check,range(len(lanes))))
    save(out/"isolation/result.json",dict(passed=passed))
    assert all(passed)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    original = jobs.actor
    for arm in DOSES:
        for color in field.COLORS:
            dest=out/"parity"/arm/color
            dest.mkdir(parents=True)
            def actor(plan,log,seed,brain,**kwargs):
                args=original(plan,log,seed,brain,**kwargs)
                if brain==out/"brain":
                    args[args.index(str(Path(jobs.player.__file__)))] = str(out/"player.py")
                    args[args.index("--brain")+1]=str(out/("brain" if arm=="scheduled" else arm))
                    args.insert(1,"FOGITOS_OPENING_CREDIT=off")
                return args
            with patch.object(jobs,"actor",actor):
                save(dest/"result.json",jobs.probe(p,dest,dict(stage="parity",white=color=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(p,path,stage,specs(p,stage),lanes)
        result=summarize(p,stage,rows)
        save(out/(stage+"-summary.json"),result)
        if stage=="safety" and not result["passed"]:
            save(out/"result.json",dict(stage=stage,**result))
            return
    for arm,h in read(out/"build.json")["binaries"].items():
        assert digest(out/("brain" if arm=="scheduled" else arm))==h
    save(out/"result.json",dict(stage="match",**result))
    # This independent factorial uses the same match harness, with a separate
    # directory so its games can never enter the primary 200-game count.
    phaseout=out/"horizon50"
    phaseout.mkdir()
    phaseplan=dict(p,output=str(phaseout.relative_to(ROOT)),module="horizon50")
    phasepath=phaseout/"protocol.json"
    save(phasepath,phaseplan)
    shutil.copy2(out/"player.py",phaseout/"player.py")
    (phaseout/"slots").mkdir()
    for i in range(6):
        (phaseout/"slots"/str(i)).touch()
    save(phaseout/"build.json",horizon50.build(p,phaseout))
    horizon50.contract(phaseout)
    for stage in ("safety","match"):
        with patch.object(jobs,"__file__",__file__):
            rows=jobs.execute(phaseplan,phasepath,stage,horizon50.specs(phaseplan,stage),lanes)
        phase=horizon50.summarize(rows,stage,interval)
        save(phaseout/(stage+"-summary.json"),phase)
        if stage=="safety" and (any(r["forfeit"] for r in rows) or
                 any(not r["grants"] for r in rows if r["arm"] in ("both","spend"))):
            save(phaseout/"result.json",dict(status="safety gate failed",**phase))
            break
        if stage=="match":
            save(phaseout/"result.json",dict(status="complete",**phase))
    scheduled_forks.run(p,path,out,lanes)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(p["id"]):
            run(p,path)
    elif sys.argv[2]=="--lane":
        with patch.object(field.lane_test,"ObservedStops",field.patient.PatientStops):
            field.lane_test.lane_contract(Path(sys.argv[3]))
    elif sys.argv[2]=="--fork":
        scheduled_forks.worker(p,Path(sys.argv[3]))
    elif p.get("module")=="horizon50":
        horizon50.play(p,Path(sys.argv[2]))
    else:
        play(p,Path(sys.argv[2]))
