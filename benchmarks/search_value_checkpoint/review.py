"""Recompute the full-game scoreboard, trace activation, and paired uncertainty after closure."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.misty_goal_roster.match import closed_audit
from benchmarks.search_value_checkpoint.study import activation, metrics, screen
from benchmarks.search_value_checkpoint.package import ARCHIVE
from benchmarks.submission_composition.study import read, save, sha


def interval(paired):
    a = np.array([paired[seed] for seed in sorted(paired)], dtype=float)
    rng = np.random.default_rng(378615)
    draws = a[rng.integers(0,len(a),size=(20000,len(a)))].mean(axis=1)
    return dict(mean=float(a.mean()), paired95=np.quantile(draws,[.025,.975]).tolist(),seeds=len(a))


def review(path):
    plan = read(path)
    root = ROOT / plan["output"]
    original = read(root/"review.json")
    assert read(root/"protocol.json") == plan and sha(root/ARCHIVE) == original["archive"]
    assert read(root/"qualification.json")["package"]["manifest"] == plan["expectedManifest"]
    pins = read(root/"pins.json")
    assert all(pins[k] == v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    checked = 0
    for name,digest in pins.items():
        if (ROOT/name).is_file():
            assert sha(ROOT/name) == digest, name
            checked += 1
    roster = read(root/"roster.json")["bots"]
    stats = defaultdict(Counter)
    seed_scores = defaultdict(dict)
    losses = []
    all_rows = []
    traces = {}
    for spec in plan["games"]:
        arm, op, stage, side = (spec[k] for k in ("arm","opponent","stage","color"))
        folder = root/arm/spec["id"]/"game"
        assert read(folder/"spec.json") == spec
        replay, result = read(folder/"replay.json"), read(folder/"summary.json")
        assert all(result[k] == v for k,v in spec.items()) and read(folder/"audit.json")["passed"]
        assert read(folder/"candidate.launch.json")["candidate"] == replay[side] == plan["labels"][arm]
        streams = [metrics(folder/(role+".jsonl")) for role in ("candidate","opponent")]
        if op == "frozen":
            assert read(folder/"opponent.launch.json")["candidate"] == plan["labels"]["release"]
            activation(streams[1],"release")
        closed_audit(replay, streams, result, [roster["candidate"], roster[op]], plan["clocks"][stage])
        counts = activation(streams[0],arm)
        assert counts == read(folder/"activation.json")
        key = "/".join((stage,arm,op))
        summary = stats[key]
        summary.update(counts)
        summary.update({"games":1,"points":result["score"],side+"Points":result["score"],
                        {1:"wins",0:"losses",.5:"draws"}[result["score"]]:1,
                        "plies":result["plies"],"decisionSeconds":sum(r["decisionSeconds"] for r in streams[0])})
        all_rows.append(result)
        if stage == "population":
            seed_scores[(arm,op)][(spec["seed"],side)] = result["score"]
            traces[(arm,op,spec["seed"],side)] = [f["move"] for f in replay["frames"][1:]]
            if result["score"] == 0 and result["reason"] == "King capturable":
                losses.append(dict(arm=arm,opponent=op,**final_decision(spec,replay["frames"],streams[0][-1])))
    def pair(a,b=None):
        if b is not None:
            assert a.keys() == b.keys()
        seeds = sorted({s for s,c in a})
        return interval({s:sum(a[s,c]-(0 if b is None else b[s,c]) for c in ("white","black"))/2 for s in seeds})
    def paired_comparison(left,right,op):
        a,b = seed_scores[left,op],seed_scores[right,op]
        first = Counter()
        for seed,color in a:
            left_line,right_line = traces[left,op,seed,color],traces[right,op,seed,color]
            index = next((i for i,(x,y) in enumerate(zip(left_line,right_line)) if x!=y),None)
            if index is not None:
                first["own" if (index%2==0)==(color=="white") else "opponent"] += 1
            else:
                first["sameOrPrefix"] += 1
        return dict(**pair(a,b),firstDivergence=dict(first))
    scores = screen(all_rows)
    assert all(original[k] == v for k,v in scores.items())
    audits = startup_audit(sorted(root.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert len(all_rows)==original["games"] and audits["initializations"]==2*len(all_rows)
    receipt = dict(games=len(all_rows),failures=0,startups=audits["initializations"],localPins=checked,
                   remotePins=len(pins),package=original["archive"],protocol=sha(path),**scores,
                   stages=dict(stats),rates={"/".join(k):pair(v) for k,v in seed_scores.items()},
                   paired={op:paired_comparison("combined","release",op) for op in ("auxiliary","misty-opening")},
                   parentComparisons={arm:paired_comparison("combined",arm,"frozen") for arm in ("slip","value")},
                   privateLosses=losses)
    target = root/"independent-review.json"
    if target.exists():
        assert read(target) == receipt
    else:
        save(target,receipt)
    print({k:receipt[k] for k in ("games","failures","eligibleForConfirmation","pointsOutOf24","paired")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    args = parser.parse_args()
    with compute_slot("independent Search and Value checkpoint replay review"):
        review(args.plan.resolve())
