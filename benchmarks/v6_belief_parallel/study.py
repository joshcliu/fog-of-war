"""Replay preselected slow v6 updates on disjoint two-core Linux lanes."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).resolve().parent


def build(out,frozen):
    text=frozen.read_text()
    update=text[text.index("int fb_observe("):text.index("int fb_move(")]
    add=update.index("        auto add=")
    eligible=update.index("            if(sampling)",add)
    close=update.index("        };",eligible)
    store="        auto store=[&](const State& child) {\n"+update[eligible:close]+"        };\n"
    update=update[:add]+store+update[add:eligible]+"            store(child);\n"+update[close:]
    left=update.index("        for(const auto& s:pool.states)")
    right=update.index("        std::vector<State> committed;",left)
    update=replace(update,update[left:right],(HERE/"enumerate.inc").read_text())
    update=replace(update,"int fb_observe(","int parallel_observe(")
    src=out/"probe.cpp"; src.write_text("#include <future>\n"+text+update+(HERE/"probe.cpp").read_text())
    exe=out/"probe"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",str(src),"-o",str(exe)],check=True)
    return exe


def replay(case, cpus, exe, destination, case_no):
    folder=ROOT/case["folder"]; side=case["side"]
    with gzip.open(folder/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    spec=json.loads((folder/"spec.json").read_bytes())
    operations=[];turn=0;target_start=0
    for ply,frame in enumerate(frames[:-1]):
        operations.append(frame[side])
        if ply%2==int(side=="black"):
            turn+=1
            if turn==case["turn"]:break
            target_start=len(operations)
            operations.append("move "+frames[ply+1]["move"])
    assert turn==case["turn"]
    digest=hashlib.sha256
    transcript="\n".join(operations)+"\n"
    trials=[]; reference=None
    modes=("one","two","two","one") if case_no%2==0 else ("two","one","one","two")
    for trial,mode in enumerate(modes):
        cmd=["taskset","-c",",".join(map(str,cpus)),str(exe),mode,side,str(spec[side+"Seed"])]
        run=subprocess.run(cmd,input=transcript,capture_output=True,text=True,timeout=900,check=True)
        (destination/f"{trial}-{mode}.txt").write_text(run.stdout)
        rows=[line.split() for line in run.stdout.splitlines()]
        assert len(rows)==len(operations)
        keys=[row[2:] for row in rows]
        if reference is None:reference=keys
        assert keys==reference,"Ordered board digests or counts differ"
        assert int(rows[-1][5])==case["expectedPositions"] and int(rows[-1][9])==case["expectedOverflows"]
        target=rows[target_start:]
        trials.append(dict(mode=mode,phaseSeconds=sum(float(x[0]) for x in target),
            totalSeconds=sum(float(x[0]) for x in rows),peakRSSKiB=max(int(x[1]) for x in rows),
            targetCandidates=sum(int(x[-1]) for x in target if x[2]=="0")))
    totals={mode:statistics.mean(t["phaseSeconds"] for t in trials if t["mode"]==mode) for mode in modes}
    result=dict(case=case,lanes=cpus,turnStart="includes actual previous own move and current private views",
        target=totals,speedup=totals["one"]/totals["two"],trials=trials,orderedOperations=len(operations),
        transcriptSha256=digest(transcript.encode()).hexdigest())
    (destination/"case.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def main(path):
    plan=json.loads(path.read_bytes()); out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        for name,pin in (plan["remoteHashes"]|plan["hashes"]).items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise RuntimeError("Changed input "+name)
        out.mkdir(exist_ok=False); shutil.copyfile(path,out/"protocol.json"); exe=build(out,ROOT/plan["base"])
        allocation=hardware(plan["resources"],4);(out/"allocation.json").write_text(json.dumps(allocation))
        def job(i):
            dest=out/str(i); dest.mkdir();return replay(plan["cases"][i],allocation["lanes"][i%len(allocation["lanes"])],exe,dest,i)
        # Waves keep per-game lanes exclusive if memory admits fewer than four.
        rows=[]; width=len(allocation["lanes"])
        for start in range(0,len(plan["cases"]),width):
            with ThreadPoolExecutor(max_workers=width) as pool:
                rows.extend(pool.map(job,range(start,min(start+width,len(plan["cases"])))))
        baseline=sum(r["target"]["one"] for r in rows); two=sum(r["target"]["two"] for r in rows)
        (out/"summary.json").write_text(json.dumps(dict(cases=rows,oneSeconds=baseline,twoSeconds=two,
            pooledSpeedup=baseline/two,mode="private observation pipeline replay, no search or scored games"),indent=2)+"\n")


if __name__=="__main__":main(Path(sys.argv[1]).resolve())
