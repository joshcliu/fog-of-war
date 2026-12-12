"""Exact one-hidden-ply deferral on the combined v7 updater, through the next reveal."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean, median
import json
import os
import random
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_belief_tail import engine_study as engine

HERE = Path(__file__).resolve().parent
JOB = "sketch5-v7-deferred-reveal-2026-11-24-v1"
PLAN = ROOT / "benchmarks/plans" / (JOB + ".json")
BASE = ROOT / "results/sketch5-v6-tactical-sampler-games-2026-11-21-v1"
HEADERS = ("runtime.hpp", "fog_evaluator.hpp", "threat_search.hpp", "sampling.hpp",
           "search.hpp", "client.hpp", "sampler.hpp", "live.inc")
METRICS = ("quiet", "ownMove", "postOwn", "reveal", "quietConstruct", "refine", "revealConstruct",
           "quietSampler", "revealSampler")


def register():
    prior = json.loads((ROOT / "benchmarks/plans/sketch5-v7-earned-forks-208-2026-11-23-v1.json").read_bytes())
    census = ROOT / "results/local-v7-view-delta-2026-11-23-v1/history-census.json"
    p = dict(id=JOB, stockfish=prior["stockfish"], modelPython=prior["modelPython"],
             censusSha=engine.digest(census), cases=[])
    pins = [HERE/"probe.cpp", HERE/"deferred.hpp", HERE/"study.py", engine.PLAN,
            Path(engine.__file__), engine.HERE/"engine.hpp", ROOT/"benchmarks/v7_compiled_view/compiled_view.hpp",
            ROOT/"benchmarks/compute_slot.py", ROOT/"benchmarks/v6_tactical_sampler/server.py",
            ROOT/"benchmarks/v6_tactical_sampler/cpu_model.py", ROOT/"benchmarks/v6_simulated_belief/data.py"]
    p["hashes"] = {str(f.relative_to(ROOT)): engine.digest(f) for f in pins}
    frozen = json.loads(engine.PLAN.read_bytes())["frozen"]
    remote = [ROOT/frozen, *(BASE/"sources"/h for h in HEADERS), *(BASE/"model"/f"{i}.npz" for i in (0,1))]
    for e in json.loads(census.read_bytes())["episodes"]:
        if "exactPreviousPool" not in e:
            continue
        folder = ROOT/"results"/e["field"]/"match"/e["game"]
        side = e["game"].split("-")[-1]
        spec = json.loads((folder/"spec.json").read_bytes())
        p["cases"].append(dict(folder=str(folder.relative_to(ROOT)), side=side, seed=spec[side+"Seed"],
                               turn=e["firstChangedTurn"], quiet=e["exactPreviousPool"], reveal=e["exactCurrentPool"],
                               specSha=engine.digest(folder/"spec.json"), replaySha=engine.digest(folder/"replay.json.gz")))
    assert len(p["cases"]) == 17
    p["remoteHashes"] = {str(f.relative_to(ROOT)):engine.digest(f) for f in remote}
    p["remoteHashes"][p["stockfish"]]=prior["remoteHashes"][p["stockfish"]]
    p.update(design="All 17 exact quiet/reveal windows of the frozen two-field slow-turn census. Private replay from the initial board. Both arms use the combined fast updater. One hidden ply only, below four million unique states. Child references intern on exact child identity, reconstruct on access, include the known own move and resolve on its private view. Charge quiet update, own action, own view, subsequent opponent reveal, both native root constructions and identical fixed refinement. No foreknowledge in quiet encoding.",
             integrity="Separate exhaustive equality audit at quiet, own move, own view and reveal. Fixed-work reconstruction with v7's frozen placement model, tactical sampler and depth-one Stockfish. Common empty search before quiet; expand the recorded own action at four roots, one iteration, then native harvest at reveal. Identical seed per case. Compare every ordered root, private history ID, sampling mass, both reaches, gift, normalized group prior/chance/reach across modes. Widen sampler expiry only in fixture to 10s and count over-120ms calls. This is not historical tree reconstruction.",
             timing="Two fast and two fast+defer trials per case (ABBA/BAAB on the same physical CPU), one separate untimed audit. Primary total seconds across cases from quiet construction through reveal search inclusive, plus belief-only timing and case wins. Gate at least 15% aggregate end-to-end improvement and median paired case improvement, no integrity differences. Cluster uncertainty by full source game. No strength games.",
             limits="At most eight physical CPU lanes, 6 GiB per process, 20 minutes per trial, no GPU.")
    if PLAN.exists() and json.loads(PLAN.read_bytes())!=p:raise ValueError("protocol already registered")
    engine.save(PLAN,p)


def build(out):
    (out/"belief.cpp").write_text(engine.make_source(json.loads(engine.PLAN.read_bytes())))
    for h in HEADERS:
        source=(BASE/"sources"/h).read_text()
        if h=="search.hpp":
            source=engine.replace_once(source,"void construct(const Pool& belief","template<class Bank> void construct(const Bank& belief")
            source=engine.replace_once(source,"auto& board=belief.states[selected.index]","const auto& board=belief.states[selected.index]")
        if h=="live.inc":
            source=engine.replace_once(source,"template<class Accept>","template<class Bank,class Accept>")
            source=engine.replace_once(source,"learned_draw(const Pool& belief","learned_draw(const Bank& belief")
            source=engine.replace_once(source,"auto& s=belief.states[indices[j]]","const auto& s=belief.states[indices[j]]")
            source=engine.replace_once(source,"start+.12","start+10.")
        if h=="sampling.hpp":
            for fn in ("model_sample","king_sample"):
                anchor="template<class Accept>\nstd::vector<SampledState> "+fn+"(const std::vector<State>& states"
                source=engine.replace_once(source,anchor,anchor.replace("class Accept","class Range,class Accept").replace("const std::vector<State>&","const Range&"))
        (out/h).write_text(source)
    for f in ("deferred.hpp","probe.cpp"):shutil.copy(HERE/f,out/f)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(out/"probe.cpp"),"-o",str(out/"reveal-probe")],check=True)


def measure(out,index,case,cpu,p):
    dest=out/str(index)
    dest.mkdir()
    events=engine.transcript(case)
    env=dict(os.environ,FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
             FOW_STOCKFISH=str(ROOT/p["stockfish"]),FOW_PRIOR_MODEL=str(BASE/"model"),
             FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    order=("fast","lazy","lazy","fast") if index%2==0 else ("lazy","fast","fast","lazy")
    reference=None
    trials=[]
    for rep,mode in enumerate((*order,"audit")):
        cmd=["taskset","-c",str(cpu),"prlimit","--as="+str(6*1024**3),"--",str(out/"reveal-probe"),
             mode,case["side"],str(case["seed"]),str(case["quiet"]),str(case["reveal"])]
        proc=subprocess.run(cmd,input=events,capture_output=True,text=True,timeout=1200,env=env)
        if proc.returncode:raise RuntimeError(f"case {index} {mode}: {proc.stderr[-2000:]}")
        trace,time=proc.stdout.rsplit("TIME ",1)
        if reference is None:
            reference=trace
            (dest/"roots.txt").write_text(trace)
        if reference!=trace:raise ValueError(f"case {index} {mode} roots or masses changed")
        if mode=="audit":continue
        values=dict(zip(METRICS,map(float,time.split()),strict=True))
        values["belief"]=sum(values[k] for k in METRICS[:4])
        values["total"]=sum(values[k] for k in METRICS[:7])
        trials.append(dict(mode=mode,**values))
    result=dict(case=index,game=case["folder"],trials=trials,
                rootCounts=[list(map(int,line.split()[1:])) for line in reference.splitlines() if line.startswith("ROOTS ")])
    engine.save(dest/"result.json",result)
    print("verified",index,case["folder"].split("/")[-1],flush=True)
    return result


def summarize(rows):
    def values(key,mode):
        return [mean(t[key] for t in row["trials"] if t["mode"]==mode) for row in rows]
    result={}
    for key in (*METRICS,"belief","total"):
        f,l=values(key,"fast"),values(key,"lazy")
        result[key]=dict(fast=sum(f),lazy=sum(l),ratio=sum(l)/sum(f) if sum(f) else None,
                         medianRatio=median(b/a for a,b in zip(f,l) if a),faster=sum(b<a for a,b in zip(f,l)))
    f,l=values("total","fast"),values("total","lazy")
    games=sorted({r["game"] for r in rows})
    idx={g:[i for i,r in enumerate(rows) if r["game"]==g] for g in games}
    rng=random.Random(20261124);ratios=[]
    for _ in range(10000):
        ids=[i for g in rng.choices(games,k=len(games)) for i in idx[g]]
        ratios.append(sum(l[i] for i in ids)/sum(f[i] for i in ids))
    ratios.sort()
    return dict(metrics=result,sourceGames=len(games),windows=len(rows),totalRatioCI=[ratios[249],ratios[9749]],
                timingPassed=result["total"]["ratio"]<=.85 and result["total"]["medianRatio"]<1,
                cases=rows)


def run():
    p=json.loads(PLAN.read_bytes())
    with compute_slot(JOB):
        for k,sha in (p["hashes"]|p["remoteHashes"]).items():
            if engine.digest(ROOT/k)!=sha:raise ValueError("pin "+k)
        out=ROOT/"results"/JOB
        out.mkdir(exist_ok=False)
        shutil.copy(PLAN,out/"protocol.json")
        build(out)
        cpus=engine.lanes(8)
        engine.save(out/"build.json",dict(binary=engine.digest(out/"reveal-probe"),cpus=cpus,
                    compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]))
        def lane(j):
            return [measure(out,i,p["cases"][i],cpus[j],p) for i in range(j,len(p["cases"]),len(cpus))]
        with ThreadPoolExecutor(max_workers=len(cpus)) as ex:
            rows=[row for group in ex.map(lane,range(len(cpus))) for row in group]
        engine.save(out/"result.json",summarize(sorted(rows,key=lambda x:x["case"])))


if __name__=="__main__":
    if sys.argv[1:]==["--register"]:register()
    else:run()
