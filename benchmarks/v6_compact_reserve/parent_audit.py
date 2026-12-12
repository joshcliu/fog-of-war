"""Inspect other legal continuations of the first fruitful spare board, using only private data."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_compact_reserve.endpoint_audit import ROOT, possibilities, save
from benchmarks.v6_live_forks.controller import replace


def run(path):
    plan=json.loads(path.read_text())
    for name,pin in plan["pins"].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:
            raise ValueError(name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    src=out/"sources"
    shutil.copytree(ROOT/plan["source"],src)
    header=src/"deep.hpp"
    s=replace(header.read_text(),"    RNG rng;","    RNG rng;\n    std::optional<State> audit_root, audit_first;")
    s=replace(s,"                if(seen.insert(f.board).second)", """                if (!audit_root) {
                    audit_root=path.front().board;
                    audit_first=f.board;
                }
                if(seen.insert(f.board).second)""")
    header.write_text(s)
    cpp=src/"cold_contract.cpp"
    inc=Path(__file__).with_name("productive_parent.inc").read_text()
    s=replace(cpp.read_text(),"int main(int argc,char** argv){",inc+"\nint main(int argc,char** argv){")
    cpp.write_text(replace(s,"            return 0;",'''            if(found){
                std::cout<<to_fen(*live.reserve.cursor.audit_root)<<std::endl;
                std::cout<<to_fen(*live.reserve.cursor.audit_first)<<std::endl;
                audit_parent(live.reserve.cursor,250000,.15);
                audit_parent(live.reserve.cursor,250000,2.);
            }
            return 0;'''))
    binary=out/"inspect"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",cpp,"-o",binary],check=True)
    cases=[]
    for case in plan["cases"]:
        spec=json.loads((ROOT/plan["linux"]/case/"spec.json").read_text())
        proc=subprocess.run([binary,"packed",spec["side"],str(spec["nativeSeed"]),"4000000","262144","491520",str(spec["bank"])],
            input=(ROOT/spec["wire"]).read_text(),text=True,capture_output=True,timeout=360)
        (out/(case+".stderr")).write_text(proc.stderr)
        proc.check_returncode()
        lines=proc.stdout.splitlines()
        meta=json.loads(lines[0])
        data=dict(case=case,replay=meta)
        if meta["completed"]:
            assert len(lines)==5
            data.update(parent=lines[1],first=lines[2],short=json.loads(lines[3]),long=json.loads(lines[4]))
            assert all(lines[2] in data[mode]["fens"] for mode in ("short","long"))
        save(out/(case+"-private.json"),data)
        cases.append((spec,data))
    prior=ROOT/plan["prior"]
    truth={r["case"]:r["historicalFEN"] for r in json.loads((prior/"summary.json").read_text())["cases"]}
    scores=[]
    for spec,data in cases:
        case=spec["id"]
        score=dict(case=case,recovered=data["replay"]["completed"])
        if score["recovered"]:
            earlier=json.loads((prior/(case+"-private.json")).read_text())["endpointFens"]
            with gzip.open(ROOT/Path(spec["receipt"]).parent/"replay.json.gz","rt") as f:
                frames=json.load(f)["frames"]
            side=spec["side"]
            ply=2*(spec["decision"]-1)+int(side=="black")
            turns=[(frames[i+1]["move"],frames[i+1][side],frames[i+2][side])
                for i in range(ply,min(ply+6,len(frames)-3),2)]
            score.update(matchedPreviousFirst=bool(earlier) and earlier[0]==data["first"],firstExact=data["first"]==truth[case])
            for mode in ("short","long"):
                v=data[mode]
                isexact=truth[case] in v["fens"]
                # Bound future propagation too. All registered fixtures have <=3 future turns.
                score[mode]=dict(unique=len(v["fens"]),exhausted=v["exhausted"],steps=v["steps"],
                                 seconds=v["seconds"],exact=isexact,
                                 supportedAtNextTurns=possibilities(v["fens"],turns,side=="white"))
        scores.append(score)
    save(out/"summary.json",dict(cases=scores,scope="Single productive ancestor, four retrospective cases, private generation before truth scoring."))
    print(scores,flush=True)


if __name__=="__main__":
    with compute_slot("Inspecting hidden continuations from a productive reserve parent"):
        run(Path(sys.argv[1]))
