"""Direct, matched evaluation of two previously frozen challengers against submitted v7."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_behavioral_prior import field as histories
from benchmarks.v7_information_cost import sighting_field as reaction

bank, infra, jobs = reaction.bank, reaction.infra, reaction.jobs
read, save, digest = reaction.read, reaction.save, reaction.digest
MODELS = {"histories": histories, "reaction": reaction}


def roster(plan):
    fixtures = infra.roster(plan, "match")
    return [dict(spec, candidate=name, id=spec["id"].replace("-weighted", "-"+name))
            for spec in fixtures for name in MODELS]


def play(plan, folder):
    spec = read(folder / "spec.json")
    name = spec["candidate"]
    module = MODELS[name]
    original = module.launch
    # Keep each original study's playing and auditing path. The output root for
    # evidence is new, but launch the exact old native executable in its own folder.
    def frozen_launch(p, row, focal, seed, log):
        return original(dict(p, output=p["parents"][name]), row, focal, seed, log)
    with patch.object(module, "launch", frozen_launch):
        module.play(plan, folder)


def interval(scores, seed):
    rng = random.Random(seed)
    samples = sorted(sum(rng.choices(scores, k=len(scores))) / len(scores) for _ in range(20000))
    return {"paired95": [samples[499], samples[19499]], "paired97_5": [samples[249], samples[19749]]}


def score(plan, rows):
    expected = {r["id"]: r for r in roster(plan)}
    assert len(rows) == len(expected) == len({r["id"] for r in rows}) == 400
    for r in rows:
        assert all(r[k] == v for k, v in expected[r["id"]].items())
    panel = {}
    by_seed = {}
    for name in MODELS:
        group = [r for r in rows if r["candidate"] == name]
        pts = {(r["seed"],r["color"]):r["points"] for r in group}
        seeds = sorted({s for s,_ in pts})
        assert len(seeds)==100
        values = [mean(pts[s,side] for side in ("black","white")) for s in seeds]
        by_seed[name] = values
        panel[name] = dict(games=len(group),points=sum(pts.values()),
                           wins=sum(v==1 for v in pts.values()),draws=sum(v==.5 for v in pts.values()),
                           losses=sum(v==0 for v in pts.values()),
                           byColor={c:sum(pts[s,c] for s in seeds) for c in ("white","black")},
                           featureTurns=sum(r["applied"] for r in group),
                           forfeits=[r["id"] for r in group if r["forfeit"]],
                           **interval(values,plan["bootstrapSeed"]))
    delta = [a-b for a,b in zip(by_seed["histories"],by_seed["reaction"])]
    return dict(games=len(rows),panels=panel,historiesMinusReaction=dict(gain=mean(delta),**interval(delta,plan["bootstrapSeed"])))


def run(plan, path):
    assert bank.state() == 1
    out = ROOT/plan["output"]
    assert not out.exists()
    pins = plan["remoteHashes"] | plan["hashes"]
    for f,h in pins.items():
        assert digest(ROOT/f)==h,f
    out.mkdir()
    save(out/"protocol.json",plan)
    save(out/"build.json",{"frozenBinaries":{k:pins[v+"/brain"] for k,v in plan["parents"].items()},
                           "v7":pins[plan["frozenExperiment"]+"/brain"],"table":pins[plan["table"]]})
    resources=bank.shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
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
    save(out/"isolation/result.json",{"passed":passed})
    if not all(passed):
        raise RuntimeError("Lane isolation contract failed before games")
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    with patch.object(jobs,"__file__",__file__):
        rows=jobs.execute(plan,path,"match",roster(plan),lanes)
    for f,h in pins.items():
        assert digest(ROOT/f)==h,f
    result=score(plan,rows)
    save(out/"match-summary.json",result)
    save(out/"result.json",dict(stage="match",summary=result))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==2:
        with bank.compute_slot(plan["id"]):
            run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
            infra.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan,Path(sys.argv[2]))
