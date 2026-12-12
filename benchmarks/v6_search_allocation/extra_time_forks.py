"""Fork v6 with its real chess clock and charge an extra ordinary search slice to one branch."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation import game_forks
from benchmarks.v6_search_allocation.boundary_probe import digest


def build(plan, out):
    src = out/"sources"
    shutil.copytree(ROOT/plan["forkSources"], src)
    header = src/"search.hpp"
    code = header.read_text()
    probe = Path(__file__).with_name("world_revision.inc").read_text()
    # Only the midturn laboratory path calls this probe. The ordinary game loop is unchanged.
    probe = replace(probe, "rounds != 32 || ", "")
    code = replace(code, "int completed=0;", probe + "\n        int completed=0;")
    code = replace(code, "const double fraction=.6;", "bool first_probe=false;\n            const double fraction=.6;")
    code = replace(code, "++completed;record_support();", """++completed;record_support();
                            if (!first_probe && (concurrent ? now() >= constructed + .25*seconds
                                                            : completed >= std::max(1,rounds/4))) {
                                capture_revision(4);
                                first_probe=true;
                            }""")
    code = replace(code, "prefix_rounds=completed;const double parked_at=now();",
                   """if(first_probe)capture_revision(8);
            prefix_rounds=completed;const double parked_at=now();""")
    code = replace(code, "Metrics manifest,actions;", """Metrics manifest,actions;
            manifest.text("leader",leader_move);manifest.text("challenger",challenger_move);
            manifest.fields["earlierGap"]=array_json(gaps[0]);manifest.fields["currentGap"]=array_json(gaps[1]);
            manifest.fields["boundaryMass"]=array_json(boundary_mass);manifest.set("omittedMass",omitted_mass);
            manifest.set("measurementSeconds",root_probe_seconds);""")
    code = replace(code, 'allocation_mode!="fixed-tail")throw', 'allocation_mode!="extra" && allocation_mode!="fixed-tail")throw')
    target_branch = 'if((allocation_mode=="leader"'
    extension = """if(allocation_mode=="extra"){
                if (!timed) throw std::runtime_error("extra time requires playing clock");
                const double available=std::max(0.,deadline-loop_end-.15);
                loop_end+=std::min(.2,available);
            }
            """
    code = replace(code, target_branch, extension + target_branch)
    header.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", out/"brain"], check=True)


def play(plan, out, spec):
    dest = out/spec["id"]
    dest.mkdir()
    row = game_forks.family(plan,spec,dest)
    if row["status"] == "complete":
        meta = json.loads((dest/"boundary.json").read_text())["features"]
        weights, early, current = (meta[k] for k in ("boundaryMass","earlierGap","currentGap"))
        assert sum(weights)>0 and meta["omittedMass"]<=1e-9 and len(weights)==len(early)==len(current)
        row["movement"] = sum(w*abs(x-y) for w,x,y in zip(weights,early,current))/sum(weights)
        row["probeSeconds"] = meta["measurementSeconds"]
        for arm in row["arms"]:
            with gzip.open(dest/(arm["tag"]+".json.gz"),"rt") as f:
                replay = json.load(f)
            focal = replay["trace"][spec["ply"]]
            assert focal["allocationMode"] == ("extra" if arm["tag"]=="extra" else "native")
            assert arm["futureStreamsSynchronized"] and focal["decisionSource"]=="search"
            assert arm["activated"]==0
            arm["searchIterations"]=focal["iterations"]
            arm["plies"]=len(replay["trace"])
        if spec["stage"] == "terminal":
            native, extra = (next(a for a in row["arms"] if a["tag"]==tag) for tag in ("native","extra"))
            row["additionalSecondsCharged"]=extra["clockCost"]-native["clockCost"]
            row["pairedPointGain"]=points(extra["outcome"],spec["side"])-points(native["outcome"],spec["side"])
    (dest/"result.json").write_text(json.dumps(row,indent=2)+"\n")
    return row


def run(path):
    plan=json.loads(path.read_text())
    for name,pin in plan["pins"].items():
        assert digest(ROOT/name)==pin,name
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out)
        stages={}
        for stage in ("contract","terminal"):
            specs=[s for s in plan["families"] if s["stage"]==stage]
            with ThreadPoolExecutor(max_workers=2) as pool:
                records=list(pool.map(lambda s:play(plan,out,s), specs))
            stages[stage]=records
            if stage=="contract":
                assert all(r["status"]=="complete" for r in records)
        completed=[r for r in stages["terminal"] if r["status"]=="complete"]
        summary=dict(enrolled=len(completed),assigned=len(stages["terminal"]),binarySha256=digest(out/"brain"),
                     cases=[dict(id=r["id"],movement=r["movement"],bankCharge=r["additionalSecondsCharged"],
                                 pointGain=r["pairedPointGain"]) for r in completed],
                     forfeits=sum(bool(a["outcome"]["failedSide"]) for r in completed for a in r["arms"]),
                     elapsedGate=bool(completed) and all(.12<=r["additionalSecondsCharged"]<=.30 for r in completed))
        (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(json.dumps(summary),flush=True)
    except BaseException as exc:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(exc)))+"\n")
        raise


if __name__ == "__main__":
    with compute_slot("Actual bank debit for an additional search slice"):
        run(Path(sys.argv[1]).resolve())
