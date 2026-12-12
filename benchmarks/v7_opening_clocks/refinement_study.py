"""Compare decision-dependent, fixed and ordinary v7 timing over matched natural games."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.d4_allocation_study import actor, probe, read, shared, matches, state, traces
from benchmarks.submission_composition.study import unpack
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks.build_refinement import build

HERE = Path(__file__).resolve().parent


def setup(p, out):
    build(ROOT/p["frozenExperiment"]/"sources", out)
    subprocess.run(["c++", "-std=c++17", "-I", str(out/"sources"), str(HERE/"refinement_contract.cpp"),
                    "-o", str(out/"contract")], check=True)
    subprocess.run([str(out/"contract")], check=True)
    misty = ROOT/".build"/p["id"]
    unpack(ROOT/p["mistyArchive"], misty, p["remoteHashes"][p["mistyArchive"]])
    adapter = misty/"benchmarks/misty_deadline_contract/adapter.py"
    original = shared.sha(adapter)
    augmented = replace(adapter.read_text(), "        self.own=chosen\n",
                         '        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(augmented, str(adapter), "exec")
    adapter.write_text(augmented)
    shared.save(out/"build.json", dict(brain=shared.sha(out/"brain"), v4AdapterBefore=original,
                v4AdapterAfter=shared.sha(adapter), source={f.name:shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()}))


def play(p, dest, spec):
    out = ROOT/p["output"]
    color = spec["color"]
    def seated(_, role, seed, log):
        candidate = role=="candidate"
        if not candidate and spec["opponent"]=="v4":
            return [sys.executable, "-I", "-S", "-B", str(ROOT/".build"/p["id"]/"launch.py"),
                    "--seed", str(seed), "--metrics", str(log)]
        brain = out/"brain" if candidate else ROOT/p["frozenExperiment"]/"brain"
        args = actor(p, log, seed, brain)
        if candidate and spec["arm"]!="off":
            args.insert(1,"FOGITOS_OPENING_REFINEMENT="+spec["arm"])
        return args
    run_match = matches.referee.run_match
    def labeled(*args, **kwargs):
        kwargs[color+"_name"] = "Fogitos "+spec["arm"]
        kwargs[("white" if color=="black" else "black")+"_name"] = "Fogitos "+spec["opponent"]
        return run_match(*args, **kwargs)
    with patch.object(matches, "command", seated), patch.object(matches.referee, "run_match", labeled):
        matches.play(p, dest)
    row = read(dest/"score.json")
    with gzip.open(dest/"replay.json.gz","rt") as handle:
        game = json.load(handle)
    frames = game["frames"]
    grants, probes, sources = [], [], Counter()
    idx = int(color=="black")
    banks = [frm["clocks"][idx] for frm in frames]
    for i, seat in enumerate(("white","black")):
        log = dest/(seat+".jsonl.gz")
        if not log.exists():
            assert game.get("failedSide")
            continue
        records = traces(log)
        moves = frames[i+1::2]
        for turn, (n,f) in enumerate(zip(records,moves), 1):
            assert n["move"]==f["move"]
            input_bank = n.get("bank", n.get("inputClockSeconds"))
            assert abs(input_bank-frames[f["ply"]-1]["clocks"][i])<.0001
            if seat!=color:
                assert "clockExtended" not in n
                continue
            sources[n["decisionSource"]]+=1
            if spec["arm"]=="off":
                assert "clockExtended" not in n
                continue
            if n.get("clockProbed"):
                assert n["clockEligible"] and 6 <= turn <= 20
                assert input_bank-n["beliefSeconds"]-n["constructionSeconds"] >= 60. - .001
                probes.append(turn)
            if n.get("clockExtended"):
                assert turn in probes
                offset=(turn-6)%5
                changed = 0<=n["clockFirstLeader"]!=n["clockProbeLeader"]
                if spec["arm"]=="scheduled":
                    assert offset>=2
                else:
                    assert changed or n["clockProbeGap"] <= .250001 or offset==4
                grants.append(turn)
    assert len({(turn-6)//5 for turn in grants})==len(grants)<=3
    return dict(row,grants=grants,probes=probes,lowestBank=min(banks),sources=dict(sources))


def summarize(rows):
    per = defaultdict(dict)
    cells = defaultdict(list)
    for r in rows:
        key=(r["opponent"], r["seed"], r["color"])
        assert r["arm"] not in per[key]
        per[key][r["arm"]]=r
        cells[r["arm"],r["opponent"]].append(r)
    table = {}
    for (arm,opp), group in cells.items():
        table[arm+"-"+opp] = dict(games=len(group),points=sum(r["points"] for r in group),
             grants=sum(len(r["grants"]) for r in group), below20=sum(r["lowestBank"]<20 for r in group))
    contrasts = {}
    for comparator in ("off","scheduled"):
        strat = defaultdict(lambda:defaultdict(list))
        for (opp,seed,_),arms in per.items():
            strat[opp][seed].append(arms["responsive"]["points"]-arms[comparator]["points"])
        assert all(len(colors)==2 for pairs in strat.values() for colors in pairs.values())
        ds={opp:[statistics.mean(colors) for colors in pairs.values()] for opp,pairs in strat.items()}
        by_opp={opp:statistics.mean(vals) for opp,vals in ds.items()}
        rng=random.Random(246204)
        draws=sorted(statistics.mean(statistics.mean(rng.choices(v,k=len(v))) for v in ds.values()) for _ in range(5000))
        contrasts[comparator]=dict(gain=statistics.mean(by_opp.values()),byOpponent=by_opp,interval=[draws[124],draws[4874]])
    cost_gap=statistics.mean(2*(len(a["responsive"]["grants"])-len(a["scheduled"]["grants"])) for a in per.values())
    errors=sum(bool(r["forfeit"]) for r in rows)
    qualify=(not errors and contrasts["off"]["gain"]>=.06 and contrasts["off"]["interval"][0]>0
             and min(contrasts["off"]["byOpponent"].values())>0 and contrasts["scheduled"]["gain"]>0 and abs(cost_gap)<=.5)
    return dict(games=len(rows),forfeits=errors,table=table,contrasts=contrasts,nominalExtraSecondsGap=cost_gap,
                advance=len(rows)==300 and qualify)


def run(p,path):
    assert state()==1
    for f,pin in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/f)==pin, f
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shared.save(out/"protocol.json",p)
    setup(p,out)
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    lanes=shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    for color in ("white","black"):
        d=out/"parity"/color
        d.mkdir(parents=True)
        shared.save(d/"report.json",probe(p,d,dict(stage="parity",white=color=="white",seed=p["probeSeed"])))
    for stage in ("safety","match"):
        specs = []
        first = p["safetySeed"] if stage=="safety" else p["firstSeed"]
        for j,opp in enumerate(p["opponents"]):
            for i in range(1 if stage=="safety" else p["pairsPerOpponent"]):
                seed=first+j*1000+i
                for color in ("white","black"):
                    for arm in p["arms"]:
                        specs.append(dict(stage=stage,id=f"{opp}-{seed}-{color}-{arm}",arm=arm,opponent=opp,seed=seed,
                             whiteSeed=seed+1000000*(i%2),blackSeed=seed+1000000*(1-i%2),color=color,workers=0))
        random.Random(first).shuffle(specs)
        shared.save(out/(stage+"-roster.json"), specs)
        def worker(spec, lane):
            d=out/stage/spec["id"];d.mkdir(parents=True,exist_ok=False)
            shared.save(d/"spec.json",spec)
            res=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=3600)
            if res["returncode"]:
                raise RuntimeError(spec["id"]+" "+(d/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True,row=read(d/"audited.json"))
        def record(r):
            with (out/(stage+"-closed.jsonl")).open("a") as handle:print(json.dumps(r),file=handle)
        done=shared.schedule(specs,lanes,worker,record)
        errors=[r for r in done if not r["ok"]]
        if errors or len(done)!=len(specs):
            shared.save(out/"result.json",dict(stage=stage,status="execution failure",errors=errors))
            raise RuntimeError("Incomplete "+stage)
        rows=[r["row"] for r in done]
        report=summarize(rows)
        shared.save(out/(stage+"-summary.json"),report)
        if stage=="safety":
            active={a:[turn for r in rows if r["arm"]==a for turn in r["grants"]] for a in ("scheduled","responsive")}
            if report["forfeits"] or not all(active.values()) or not any((turn-6)%5!=2 for turn in active["responsive"]):
                shared.save(out/"result.json",dict(status="stopped at safety",scores=report,grants=active))
                return
    shared.save(out/"result.json",dict(status="complete",scores=report))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if len(sys.argv)>2:
        dest=Path(sys.argv[2])
        shared.save(dest/"audited.json",play(p,dest,read(dest/"spec.json")))
    else:
        with compute_slot("Test private-policy-based refinement against fixed timing and v7 in a varied field"):
            run(p,path)
