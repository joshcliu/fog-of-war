"""Play preregistered branches from one mid-search snapshot per opening family."""
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation import game_forks


def run(path, plan):
    for name, expected in (plan["hashes"] | plan.get("remoteHashes", {})).items():
        if shared.sha(ROOT/name) != expected:
            raise ValueError(f"Input hash mismatch for {name}")
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    game_forks.build(ROOT/plan["base"], out)
    shared.save(out/"build.json", dict(binary=shared.sha(out/"brain"), system=platform.platform(),
                sourceHashes={f.name: shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()},
                compiler=subprocess.check_output(["c++", "--version"], text=True).splitlines()[0]))
    remote = plan["machine"] == "Sketch5"
    if remote:
        alloc = shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
        shared.bounded.LANES = alloc["lanes"]
        shared.save(out/"allocation.json", alloc)

    def one(spec, lane=None):
        dest = out/spec["id"]
        dest.mkdir(exist_ok=False)
        shared.save(dest/"spec.json", spec)
        if remote:
            receipt = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],
                dest/"worker",lane,timeout=plan["familyWallSeconds"])
            if receipt["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1500:])
        else:
            shared.save(dest/"result.json",game_forks.family(plan,spec,dest))
        return json.loads((dest/"result.json").read_text())

    def publish(row):
        with (out/"closed.jsonl").open("a") as log:
            print(json.dumps(row),file=log)
        print(row.get("id",row.get("spec",{}).get("id")),row.get("status",row.get("error")),flush=True)

    for stage in ("contract", "terminal"):
        specs = [spec for spec in plan["families"] if spec["stage"] == stage]
        if remote:
            rows = shared.schedule(specs, alloc["lanes"], one, publish)
        else:
            rows = []
            for spec in specs:
                row=one(spec)
                publish(row)
                rows.append(row)
        if len(rows)!=len(specs) or any(not row["ok"] for row in rows):
            raise RuntimeError(f"{stage} stopped for integrity review")
        enrolled = [row for row in rows if row["status"]=="complete"]
        if stage=="contract":
            if len(enrolled)!=len(specs):
                raise RuntimeError("contract missing an assigned origin")
            shared.save(out/"contract.json",dict(passed=True,fixtures=len(specs)))
            continue
        totals={}
        changes={}
        failures=[]
        for row in enrolled:
            ordinary=next(a for a in row["arms"] if a["tag"]=="native")
            for arm in row["arms"]:
                tag=arm["tag"]
                totals[tag]=totals.get(tag,0.)+points(arm["outcome"],row["side"])
                changes[tag]=changes.get(tag,0)+int(arm["choice"]!=ordinary["choice"])
                if arm["outcome"]["failedSide"]:
                    failures.append(dict(family=row["id"],tag=tag,**arm["outcome"]))
        shared.save(out/"summary.json",dict(assigned=len(rows),enrolled=len(enrolled),points=totals,
            firstMoveChanges=changes,forfeits=failures,scope="engineering feasibility; no model or strength selection"))
        print("terminal",len(enrolled),totals,flush=True)


if __name__ == "__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    if len(sys.argv)==3:
        dest=Path(sys.argv[2])
        shared.save(dest/"result.json",game_forks.family(plan,json.loads((dest/"spec.json").read_text()),dest))
    else:
        with compute_slot("v6 search allocation game forks"):
            out=ROOT/plan["output"]
            if out.exists():raise FileExistsError(out)
            try:
                run(path, plan)
            except BaseException as error:
                if out.exists():shared.save(out/"failure.json",dict(error=repr(error)))
                raise
