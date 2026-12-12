"""Measure whether early revision predicts later changes on the playing clock."""
from pathlib import Path
from types import SimpleNamespace
import json
import shutil
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation.boundary_probe import digest, replay
from benchmarks.v6_search_allocation.world_revision import midranks


def build(plan, out):
    source = out / "sources"
    shutil.copytree(ROOT / plan["fixedProbe"], source)
    header = source / "search.hpp"
    code = header.read_text()
    code = replace(code, "if (rounds != 32 ||", "if (rounds != 0 ||")
    code = replace(code, "completed++;record_support();capture_revision(completed);", """
                    completed++;record_support();
                    if (!rounds && stage < 3) {
                        const double fraction = (now() - constructed) / seconds;
                        if (fraction >= sample_at[stage]) {
                            measured_fraction[stage] = fraction;
                            const double before_probe = now();
                            capture_revision(sample_tag[stage]);
                            measured_cost[stage] = now() - before_probe;
                            ++stage;
                        }
                    }""")
    code = replace(code, "int completed=0;", """int stage=0;
        Vec measured_fraction(3), measured_cost(3);
        const std::array<double,3> sample_at={.25,.60,.90};
        const std::array<int,3> sample_tag={4,8,32};
        int completed=0;""")
    code = replace(code, "if(rounds==32){", """if(!rounds && stage==3){
            m.fields["sampleFractions"]=array_json(measured_fraction);
            m.fields["sampleSeconds"]=array_json(measured_cost);""")
    header.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", source/"brain.cpp", "-o", out/"probe"], check=True)


def measure(plan, out, spec, repeat):
    private = json.loads((ROOT / spec["input"]).read_text())
    packet = {key: private[key] for key in ("privateWire", "ownMoves")}
    args = SimpleNamespace(brain=out/"probe", engine=ROOT/plan["engine"], rounds=0, seed=spec["seed"])
    rows = replay(args, spec["side"], packet)
    row = rows[-1]
    result = dict(id=spec["id"], repeat=repeat, opponent=spec["opponent"], opening=spec["opening"],
                  move=row["choice"], searched=row.get("iterations", 0), eligible=False)
    if "sampleFractions" in row:
        result.update(fractions=row["sampleFractions"], costs=row["sampleSeconds"])
        fractions = np.array(result["fractions"])
        w = np.array(row["revisionMass"])
        if (not len(w) or w.sum() <= 0 or row["revisionOmitted"] > 1e-9
                or np.any(fractions - [.25,.60,.90] > .10)):
            return result
        w = w / w.sum()
        before, boundary, later = (np.array(row[k]) for k in ("revision4", "revision8", "revision32"))
        assert all(v.shape == w.shape and np.isfinite(v).all() for v in (before, boundary, later))
        assert np.isfinite(w).all() and (w >= 0.).all()
        result.update(eligible=True, leader=row["revisionLeader"], challenger=row["revisionChallenger"],
                      movement=float(w @ abs(boundary-before)), spread=float(np.sqrt(w @ (boundary-w@boundary)**2)),
                      revision=float(abs(w @ (later-boundary))), usableFeatureMillis=1000*sum(result["costs"][:2]))
    return result


def grade(rows):
    samples = [{r["id"]:r for r in rows if r["repeat"] == i and r["eligible"]} for i in (0,1)]
    ids = sorted(samples[0].keys() & samples[1].keys())
    if len(ids) < 18:
        return dict(passed=False, complete=len(ids), reason="Insufficient positions in both timed replays")
    def correlation(x, y):
        x, y = midranks(x), midranks(y)
        if x.std() == 0 or y.std() == 0:
            return None
        return float(np.corrcoef(x,y)[0,1])
    reports = []
    for sample in samples:
        def high(feature):
            ordered = sorted(ids, key=lambda key:(-sample[key][feature],key))
            selected = [sample[key]["revision"] for key in ordered[:len(ids)//4]]
            return float(np.mean(selected))
        reports.append(dict(allMean=float(np.mean([sample[key]["revision"] for key in ids])),
                            highMovement=high("movement"), highSpread=high("spread"),
                            rankCorrelation=correlation([sample[key]["movement"] for key in ids],
                                                        [sample[key]["revision"] for key in ids])))
    agreement = correlation(*([sample[key]["movement"] for key in ids] for sample in samples))
    costs = [sample[key]["usableFeatureMillis"] for sample in samples for key in ids]
    p95 = float(np.quantile(costs,.95))
    passed = (agreement is not None and agreement >= .35 and p95 <= 10.
              and all(r["rankCorrelation"] is not None and r["rankCorrelation"] > 0
                      and r["highMovement"] >= max(r["allMean"], r["highSpread"])+.02 for r in reports))
    return dict(passed=passed, complete=len(ids), independentOpenings=len({samples[0][i]["opening"] for i in ids}),
                repeats=reports, movementRepeatCorrelation=agreement, featureMillisMedian=float(np.median(costs)),
                featureMillis95=p95)


def run(path):
    plan = json.loads(path.read_text())
    for name, pin in plan["pins"].items():
        assert digest(ROOT/name) == pin, name
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    try:
        build(plan,out)
        rows = []
        for repeat in (0,1):
            specs = plan["cases"] if repeat == 0 else reversed(plan["cases"])
            for spec in specs:
                row = measure(plan,out,spec,repeat)
                (out/f"{spec['id']}-{repeat}.json").write_text(json.dumps(row)+"\n")
                rows.append(row)
        summary = grade(rows)
        summary.update(binarySha256=digest(out/"probe"), replays=len(rows))
        (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(json.dumps(summary),flush=True)
    except BaseException as exc:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(exc)))+"\n")
        raise


if __name__ == "__main__":
    with compute_slot("Timed repeatability of private search revisions"):
        run(Path(sys.argv[1]).resolve())
