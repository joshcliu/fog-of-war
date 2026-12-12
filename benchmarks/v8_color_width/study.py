"""Independent paired screen of a fixed, seat-routed wide search against v7."""
from collections import Counter
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_root_width import study as wide

grid, field = wide.grid, wide.field
direct_command = wide.command
native_probe = field.jobs.probe
ROUTER = Path(__file__).with_name("route.sh")


def setup(plan, out):
    parent = ROOT / plan["widthStudy"]
    sha = field.read(parent/"build.json")["brain"]
    assert grid.engine.digest(parent/"brain") == sha == plan["remoteHashes"][plan["widthStudy"]+"/brain"]
    shutil.copy2(parent/"brain", out/"brain")
    shutil.copyfile(ROUTER, out/"color-brain")
    (out/"color-brain").chmod(0o755)
    route_sha = grid.engine.digest(out/"color-brain")
    assert route_sha == plan["hashes"][str(ROUTER.relative_to(ROOT))]
    return dict(brain=sha, router=route_sha, parent=plan["widthStudy"], modes=plan["seatModes"])


def roster(plan):
    specs = []
    for row in field.fixture(plan,"match"):
        if row["arm"] != "challenger":
            continue
        side = row["color"]
        specs.append(dict(row, policy="routed", mode=plan["seatModes"][side]))
        if side=="black":
            specs.append(dict(row, policy="ordinaryBlack", mode="wide2",
                              id=row["id"].replace("challenger","ordinary-refill")))
    return specs


def command(plan,spec,side,out,dest):
    if side != spec["color"] or spec["policy"] == "ordinaryBlack":
        return direct_command(plan,spec,side,out,dest)
    args = field.jobs.actor(plan,dest/(side+".jsonl"),spec[side+"Seed"],out/"color-brain")
    return [*args,"--laboratory"]


def probe(plan,dest,spec):
    result = native_probe(plan,dest,spec)
    side = "white" if spec["white"] else "black"
    mode = plan["seatModes"][side]
    trial = dict(color=side,policy="routed",mode=mode)
    trial[side+"Seed"] = spec["seed"]
    rows = []
    for tag,make in (("direct",direct_command),("routed",command)):
        folder = dest/tag
        folder.mkdir()
        args = make(plan,trial,side,ROOT/plan["output"],folder)
        args[args.index("--rounds")+1] = "8"
        field.jobs.short_trial(plan,folder,args,spec["white"],None,1)
        turn = field.read(folder/(side+".jsonl"))
        assert turn["decisionSource"] == "search"
        cfg = plan["variants"][mode]
        wide.search_counts(turn,cfg["target"],cfg["extra"],cfg["window"])
        rows.append({k:turn[k] for k in ("rootTarget","extraRootBudget","growthMode","positions",
                     "rootWorlds","iterations","expansions","move","strategy")})
    assert rows[0] == rows[1], (side,rows)
    return dict(result,seat=side,mode=mode,directAndRouted=rows)


def summarize(plan,specs,rows):
    expected = {r["id"]:r for r in specs}
    assert len(expected)==len(specs)==len(rows)==len({r["id"] for r in rows})==600
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    cells = {(r["seed"],r["color"],r["policy"]):r for r in rows}
    seeds = sorted({r["seed"] for r in rows})
    assert len(cells)==600 and len(seeds)==len({tuple(r["opening"]) for r in rows})==200
    def interval(values):
        rng = random.Random(plan["bootstrapSeed"])
        means = sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
        return [means[499],means[19499]]
    def score(group):
        points = [r["points"] for r in group]
        usage = Counter()
        for r in group:
            usage.update(r["usage"])
            usage["fallbackTurns"] += r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        return dict(points=sum(points),games=len(points),wdl={k:points.count(v) for k,v in (("W",1),("D",.5),("L",0))},
                    forfeits=[dict(game=r["id"],side=r["forfeit"],reason=r["reason"]) for r in group if r["forfeit"]],
                    usage=dict(usage))
    white = [cells[s,"white","routed"] for s in seeds]
    black = [cells[s,"black","routed"] for s in seeds]
    control = [cells[s,"black","ordinaryBlack"] for s in seeds]
    assert all(a["opening"]==b["opening"]==c["opening"] and
               a["whiteSeed"]==b["whiteSeed"]==c["whiteSeed"] and
               a["blackSeed"]==b["blackSeed"]==c["blackSeed"] for a,b,c in zip(white,black,control))
    ci = interval([(a["points"]+b["points"])/2 for a,b in zip(white,black)])
    delta = [b["points"]-c["points"] for b,c in zip(black,control)]
    primary,white_score,black_score = score(white+black),score(white),score(black)
    primary["openingPaired95"] = ci
    actual = (white_score["usage"].get("extraWindowNodes",0)>0 and black_score["usage"].get("extraWindowNodes",0)>0
              and black_score["usage"].get("additionalBoards",0)>0 and white_score["usage"].get("additionalBoards",0)==0)
    passed = bool(primary["points"]>=240 and ci[0]>.5 and not primary["forfeits"] and actual)
    return dict(primary=primary,white=white_score,black=black_score,ordinaryBlack=score(control),
                blackRefillDifference=sum(delta)/len(delta),blackRefillPaired95=interval(delta),
                realizedTreatment=bool(actual),qualifiesForIndependentReplication=passed)


if __name__=="__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan["id"]),patch.object(field.jobs,"probe",probe),
                  patch.multiple(grid,build=setup,roster=roster,summarize=summarize,__file__=__file__)):
                grid.run(plan,path)
            out = ROOT/plan["output"]
            assert grid.engine.digest(out/"color-brain")==field.read(out/"build.json")["router"]
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; hold further admissions")
            with patch.object(wide,"command",command):
                wide.game(plan,Path(sys.argv[2]))
