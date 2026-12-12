"""Run Linux release parity and heap-copy gates before terminal data collection."""
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_forced_pairs.family import opening_key
from benchmarks.paper_clock import study as shared
from benchmarks.v6_search_allocation import game_study, midturn_contract

def grade(out,plan):
    origins=[]
    for spec in plan["families"]:
        if spec["stage"]!="terminal":continue
        dest=out/spec["id"]
        result=json.loads((dest/"result.json").read_text())
        if result["status"]!="complete":continue
        with gzip.open(dest/"origin.json.gz","rt") as f:
            moves=[m["move"] for m in json.load(f)["trace"]]
        arms={a["tag"]:a for a in result["arms"]}
        scores={tag:points(a["outcome"],spec["side"]) for tag,a in arms.items()}
        legal=True
        for tag,a in arms.items():
            with gzip.open(dest/(tag+".json.gz"),"rt") as f:replay=json.load(f)
            if not replay["trace"][len(moves):]:
                legal=False
            if a["outcome"]["reason"].startswith("Illegal move") and len(replay["trace"])==len(moves):
                legal=False
        origins.append(dict(id=spec["id"],opening=opening_key(moves),scores=scores,
            repeatedNativeDifference=scores["nativeRepeat"]-scores["native"],
            gains={tag:scores[tag]-scores["native"] for tag in ("leader","challenger")},
            active={tag:arms[tag]["activated"]>0 for tag in ("leader","challenger")},
            synchronized=all(a.get("futureStreamsSynchronized",False) for a in arms.values()),
            firstMoveLegal=legal))
    n=len(origins)
    active={tag:sum(r["active"][tag] for r in origins) for tag in ("leader","challenger")}
    passed=n>=12 and min(active.values())*2>=n and all(r["synchronized"] and r["firstMoveLegal"] for r in origins)
    shared.save(out/"mechanism.json",dict(eligible=n,assigned=16,differentOpeningFamilies=len({r["opening"] for r in origins}),
        activatedOrigins=active,passed=passed,families=origins,permits="repeated-stream measurement only"))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    out=ROOT/plan["output"]
    gate_path=ROOT/plan["linuxContract"]
    gate=json.loads(gate_path.read_text())
    with compute_slot("v6 Linux search allocation validation and terminal feasibility"):
        if out.exists() or (ROOT/gate["output"]).exists():
            raise FileExistsError("Previous results exist for this launch")
        try:
            midturn_contract.run(gate,gate_path)
            checks=json.loads((ROOT/gate["output"]/"summary.json").read_text())
            if not checks["passed"] or checks["equalControlPairs"]!=4:
                raise RuntimeError("Native heap-copy gate failed")
            game_study.run(path,plan)
            grade(out,plan)
        except BaseException as error:
            evidence=out if out.exists() else ROOT/gate["output"]
            if evidence.exists():shared.save(evidence/"failure.json",dict(error=repr(error)))
            raise
