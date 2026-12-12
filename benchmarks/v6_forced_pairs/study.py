"""Sketch5 qualification and terminal action-pair pilot. Never resumes a completed slot."""
import json
import random
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_forced_pairs import build, family
from benchmarks.v6_live_forks.study import points


def grade(rows, plan):
    enrolled = [r for r in rows if r["enrolled"]]
    assert len({r["opening"] for r in enrolled}) == len(enrolled)
    controls, gains, cells = [], [], defaultdict(list)
    failures = Counter()
    scores = Counter()
    selected = 0
    missing = [r["spec"]["id"] for r in rows if not r["enrolled"]]
    for row in enrolled:
        spec = row["spec"]
        deltas = []
        for pair in row["pairs"]:
            for arm, outcome in pair.items():
                assert outcome["result"] in ("1-0", "1/2-1/2", "0-1")
                if outcome["failedSide"]:
                    failures[(spec["stage"],arm,outcome["failedSide"],outcome["reason"])] += 1
                scores[(spec["stage"],arm)] += points(outcome, spec["side"])
            deltas.append(points(pair["b"],spec["side"])-points(pair["a"],spec["side"]))
        if spec["stage"] == "control":
            assert len(deltas) == 2
            controls.append(sum(deltas)/2)
        else:
            assert len(deltas) == 4
            switch = sum(deltas[:2]) > 0
            selected += switch
            gain = sum(deltas[2:])/2 if switch else 0.
            gains.append(gain)
            cells[(spec["side"],spec["opponent"],spec["phase"])].append(gain)
    # Exact two-sided sign-flip control over independent opening families.
    observed = abs(sum(controls))
    extreme = sum(abs(sum(-x if mask & (1<<i) else x for i,x in enumerate(controls))) >= observed
                  for mask in range(1 << len(controls)))
    control_p = extreme / (1 << len(controls))
    lower = mean = None
    if gains:
        rng = random.Random(plan["bootstrapSeed"])
        means = sorted(sum(rng.choice(cell) for cell in cells.values() for _ in cell)/len(gains)
                       for _ in range(10000))
        mean, lower = sum(gains)/len(gains), means[999]
    complete = len(gains)==64 and len(controls)==8 and not missing
    return dict(status="complete" if complete else "incomplete enrollment", families=len(gains),
                sameMoveFamilies=len(controls), unfilled=missing, switchByFirstTwo=selected,
                points={"/".join(k):v for k,v in scores.items()},
                forfeits={"/".join(k):v for k,v in failures.items()},
                pairedHeldOutGain=mean, oneSided90Lower=lower, sameMoveSignFlipP=control_p,
                signalGate=bool(complete and control_p >= .05 and mean >= .02 and lower > 0),
                interpretation="Same-hidden-position repeatability. A passing pilot permits a new training protocol.")


def run(path, plan):
    for name, expected in (plan["hashes"] | plan["remoteHashes"]).items():
        if shared.sha(ROOT/name) != expected:
            raise RuntimeError(f"pinned input changed: {name}")
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    (out/"openings").mkdir()
    build.build(out)
    shared.save(out/"build.json",dict(binary=shared.sha(out/"brain"),
                sources={f.name:shared.sha(f) for f in (out/"sources").iterdir()},
                compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]))
    alloc = shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]

    def one(spec,lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,
                                          timeout=plan["familyWallSeconds"])
        if receipt["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
        return json.loads((dest/"result.json").read_text())

    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
        print(row["spec"]["id"],row.get("enrolled"),row.get("error",""),flush=True)

    for stage, specs in (("qualification",plan["qualification"]),("pilot",plan["slots"])):
        rows=shared.schedule(specs,alloc["lanes"],one,publish)
        errors=[r for r in rows if not r["ok"]]
        if errors or len(rows)!=len(specs):
            shared.save(out/"summary.json",dict(status=f"{stage} stopped",errors=errors,closed=len(rows),
                                                scheduled=len(specs),signalGate=False))
            raise RuntimeError(f"{stage} integrity failure; retained all available evidence")
        if stage=="qualification":
            shared.save(out/"qualification.json",dict(passed=True,fixtures=len(rows),cases=[r["spec"]["id"] for r in rows]))
        else:
            shared.save(out/"summary.json",grade(rows,plan))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    if len(sys.argv)==3:
        dest=Path(sys.argv[2])
        spec=json.loads((dest/"spec.json").read_text())
        shared.save(dest/"result.json",family.run(plan,spec,dest))
    else:
        with compute_slot("v6 forced paired continuations"):
            run(path,plan)
