"""Same-session three-way comparison with the submitted sampler's 120 ms expiry."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_deferred_reveal import family, study
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.compute_slot import compute_slot

JOB="sketch5-v7-deferred-playing-clock-2026-11-24-v1"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")
ARMS=("plain","fast","lazy")


def register():
    p=json.loads(family.PLAN.read_bytes())
    for path in (family.PLAN,Path(__file__)):
        p["hashes"][str(path.relative_to(ROOT))]=engine.digest(path)
    p.update(id=JOB,
             design="Aligned, same-session decomposition on the same 17 mechanism windows. Plain is the unchanged faster updater. Fast adds only the reveal-square certificate. Lazy adds exact one-opponent-move deferral through that same certified reveal. Two trials per arm per window on one physical CPU, rotated and mirrored order. Warm the frozen placement worker on private prefix events before the target so its recurrent history is current, using one compatible hypothesis. Restore the submitted 120ms tactical sampler expiry; keep every ordinary timeout. Weaken no verification of legality or prior below-cap counts.",
             integrity="Keep full ordered root/weight signatures at quiet and reveal for every arm and both repeats, including whether learned sampling expired. Report any differences and deadline disagreements. This supplements the exhaustive board-parity and fixed-work audit. Fixed previous tree workload, no complete game clocks or strength games.",
             timing="Report both time ratios against the same-session plain arm, also lazy against fast. Bootstrap full source games. All below-cap windows are reused diagnostic positions. Report exact signature matches including within-arm repetitions; timeout variation is an outcome. First registered 15% total reduction is the practical target.")
    if PLAN.exists() and json.loads(PLAN.read_bytes())!=p:raise ValueError("protocol locked")
    engine.save(PLAN,p)


def build(out):
    family.build_family(out)
    live=out/"live.inc"
    live.write_text(engine.replace_once(live.read_text(),"start+10.","start+.12"))
    f=out/"probe.cpp"
    s=engine.replace_once(f.read_text(),'if (search.sample_expired) throw std::runtime_error("learned sampler timed out");',
                          'std::cout<<"EXPIRED "<<search.sample_expired<<"\\n";')
    s=engine.replace_once(s,'if(pool.overflow_updates)throw',
                          'client.evaluate({enemy_placement(pool.states.at(0),side)},now()+10.);\n    if(pool.overflow_updates)throw')
    s=engine.replace_once(s,'else nextReveal(pool.states,events[q+3],pool);',
                          'else if (std::string(argv[1])=="plain")step(pool,events[q+3]);\n    else nextReveal(pool.states,events[q+3],pool);')
    f.write_text(s)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(f),"-o",str(out/"reveal-probe")],check=True)


def measure(out,i,c,cpu,p):
    import hashlib
    env=dict(os.environ,FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
             FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),FOW_PRIOR_MODEL=str(study.BASE/"model"),
             FOW_STOCKFISH=str(ROOT/p["stockfish"]),OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    rows=[]
    dest=out/str(i);dest.mkdir()
    events=engine.transcript(c)
    order=ARMS[i%3:]+ARMS[:i%3]
    if (i//3)%2:order=order[::-1]
    for j,mode in enumerate(order+order[::-1]):
        cmd=["taskset","-c",str(cpu),"prlimit","--as="+str(6*1024**3),"--",str(out/"reveal-probe"),
             mode,c["side"],str(c["seed"]),str(c["quiet"]),str(c["reveal"])]
        result=subprocess.run(cmd,input=events,capture_output=True,text=True,timeout=1200,env=env)
        if result.returncode:raise RuntimeError(f"case {i} {mode}: {result.stderr[-2000:]}")
        roots,timing=result.stdout.rsplit("TIME ",1)
        (dest/f"{j}-{mode}.txt").write_text(result.stdout)
        blocks=roots.split("EXPIRED ")[1:]
        assert len(blocks)==2
        # Store the status separately so numerical-equivalence counts compare actual outputs only.
        sig=[];expired=[]
        for block in blocks:
            flag,outputs=block.split("\n",1)
            expired.append(bool(int(flag)))
            sig.append(hashlib.sha256(outputs.encode()).hexdigest())
        vals=dict(zip(study.METRICS,map(float,timing.split()),strict=True))
        vals["belief"]=sum(vals[k] for k in study.METRICS[:4])
        vals["total"]=sum(vals[k] for k in study.METRICS[:7])
        rows.append(dict(mode=mode,signature=sig,expired=expired,**vals))
    record=dict(case=i,game=c["folder"],trials=rows)
    engine.save(dest/"result.json",record)
    print("completed",i,flush=True)
    return record


def run():
    p=json.loads(PLAN.read_bytes())
    with compute_slot(JOB):
        for k,h in (p["hashes"]|p["remoteHashes"]).items():
            if engine.digest(ROOT/k)!=h:raise ValueError("pin "+k)
        assert json.loads((ROOT/"results"/family.JOB/"result.json").read_bytes())["windows"]==17
        out=ROOT/"results"/JOB;out.mkdir(exist_ok=False)
        shutil.copy(PLAN,out/"protocol.json")
        build(out)
        cpus=engine.lanes(8)
        engine.save(out/"build.json",dict(binary=engine.digest(out/"reveal-probe"),cpus=cpus))
        def lane(j):
            return [measure(out,i,p["cases"][i],cpus[j],p) for i in range(j,len(p["cases"]),len(cpus))]
        with ThreadPoolExecutor(max_workers=len(cpus)) as ex:
            rows=sorted((r for group in ex.map(lane,range(len(cpus))) for r in group),key=lambda r:r["case"])
        pairs={}
        for control,challenger in (("plain","fast"),("plain","lazy"),("fast","lazy")):
            translated=[dict(case=r["case"],game=r["game"],trials=[dict(t,mode="fast" if t["mode"]==control else "lazy")
                        for t in r["trials"] if t["mode"] in (control,challenger)]) for r in rows]
            summary=study.summarize(translated);summary.pop("cases")
            pairs[control+"-"+challenger]=summary
        identical=[sum(len({t["signature"][k] for t in r["trials"]})==1 for r in rows) for k in (0,1)]
        expired={arm:[sum(t["expired"][k] for r in rows for t in r["trials"] if t["mode"]==arm)
                      for k in (0,1)] for arm in ARMS}
        engine.save(out/"result.json",dict(comparisons=pairs,windows=len(rows),identicalAcrossAllSix=identical,
                                           expiredCalls=expired,cases=rows))


if __name__=="__main__":
    if sys.argv[1:]==["--register"]:register()
    else:run()
