"""Read a mid-search feature snapshot from an isolated fixed-work v6 replay."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.controller import replace


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def instrument(source):
    source = replace(source, "int completed=0;std::vector<bool> stable;", """
        Vec boundary_policy, boundary_values, boundary_visits, boundary_variance;
        int completed=0;std::vector<bool> stable;""")
    source = replace(source, "completed++;record_support();", """completed++;record_support();
                    if(rounds==8 && completed==4){
                        boundary_policy=actual->rm.strategy;
                        boundary_values=actual->utilities;
                        boundary_visits=actual->selected;
                        for(size_t i=0;i<actual->actions.size();++i)
                            boundary_variance.push_back(actual->m2[i]/actual->count[i]);
                    }""")
    return replace(source, 'm.set("recallEntries",recall.links.size());', '''m.set("recallEntries",recall.links.size());
        if(!boundary_policy.empty()){
            Metrics rows;
            for(size_t i=0;i<actual->actions.size();++i)
                rows.fields[uci(actual->actions[i])]=array_json({boundary_policy[i],boundary_values[i],
                    boundary_visits[i],boundary_variance[i]});
            m.fields["allocationBoundary"]=rows.json();
        }''')


def replay(args, side, archived):
    worker = Worker(args, "candidate", side)
    try:
        views, rows = [], []
        prior_moves = archived["ownMoves"]
        for line in archived["privateWire"]:
            if len(line)==64:
                views.append(line)
                continue
            seq=len(rows)+1
            forced=prior_moves[seq-1] if seq<=len(prior_moves) else "-"
            end=time.monotonic()+120
            worker.send(wire(seq, "-", forced, float(line), end, views))
            row=worker.read(end)
            assert row and row["seq"]==seq and row["choice"]!="-"
            if forced!="-":assert row["choice"]==forced
            rows.append(row)
            views=[]
        assert not views and len(rows)==len(prior_moves)+1
        return rows
    finally:
        worker.close()


def run(path):
    p=json.loads(path.read_text())
    for file,h in p["hashes"].items():assert digest(ROOT/file)==h,file
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    results=[]
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        src=work/"src";shutil.copytree(ROOT/p["base"],src)
        builds={}
        for label in ("native","probe"):
            if label=="probe":
                header=src/"search.hpp";header.write_text(instrument(header.read_text()))
            subprocess.run(["c++","-std=c++17","-pthread","-O3",src/"brain.cpp","-o",work/label],check=True)
            builds[label]=digest(work/label)
        for n,c in enumerate(p["cases"]):
            stream=json.loads((ROOT/c["input"]).read_text())
            runs={}
            for label in builds:
                args=SimpleNamespace(brain=work/label,engine=ROOT/p["engine"],rounds=8,seed=p["firstSeed"]+n)
                runs[label]=replay(args,c["side"],stream)
            for a,b in zip(runs["native"],runs["probe"],strict=True):
                for key in ("choice","positions","iterations","expansions","rootWorlds","strategy"):
                    assert a[key]==b[key],(c["id"],key)
            last=runs["probe"][-1];actions=last["allocationBoundary"]
            assert len(actions)>=2 and all(len(v)==4 and all(map(math.isfinite,v)) for v in actions.values())
            assert abs(sum(v[0] for v in actions.values())-1)<1e-6
            leader=min(actions,key=lambda m:(-actions[m][0],m))
            challenger=min((m for m in actions if m!=leader),key=lambda m:(-actions[m][1],m))
            results.append(dict(id=c["id"],ply=stream["ply"],side=c["side"],phase=c["phase"],
                                actions=actions,leader=leader,challenger=challenger,nativeFinal=last["choice"],
                                carried=last["carriedWorlds"],rootWorlds=last["rootWorlds"],parityTurns=len(runs["probe"])))
    (out/"features.json").write_text(json.dumps(results,indent=2)+"\n")
    summary=dict(binaryHashes=builds,cases=len(results),parityTurns=sum(r["parityTurns"] for r in results),
                 numberOfActions=[len(r["actions"]) for r in results],
                 distinctOpportunities=sum(r["actions"][r["leader"]]!=r["actions"][r["challenger"]] for r in results))
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n");print(summary)


if __name__=="__main__":
    with compute_slot("v6 allocation private boundary probe"):run(Path(sys.argv[1]))
