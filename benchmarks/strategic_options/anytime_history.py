"""Complete an observation-contingent policy on a representative sample before widening."""
from hashlib import sha256
from pathlib import Path
from random import Random
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.histogram import king_square
from benchmarks.strategic_options.history_plans import HERE, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options, safe_menu
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, sha

COMPLETE = {"changed", "ordinary preferred", "no contrasting plans"}


def representatives(worlds, weights, white):
    # Distinct physical indices in disjoint strata. Conditional on the RNG draw,
    # each representative carries its whole stratum's probability into later observations.
    keys = [sha256(f.encode()).digest() for f in worlds]
    order = sorted(range(len(worlds)), key=lambda i:(king_square(worlds[i], "k" if white else "K"), keys[i]))
    rng = Random(b"fogitos-first-eight-v1" + b"".join(keys[i] for i in order))
    indices, masses = [], []
    for group in range(8):
        chunk = order[group*len(order)//8:(group+1)*len(order)//8]
        mass = sum(weights[i] for i in chunk)
        point = rng.random()*mass
        choice = chunk[-1]
        for i in chunk:
            point -= weights[i]
            if point < 0:
                choice = i
                break
        indices.append(choice)
        masses.append(mass)
    assert len(set(indices)) == 8 and abs(sum(masses)-sum(weights)) < 1e-9
    return [worlds[i] for i in indices], masses


def decide(engine, row, view, instrument, end, anytime):
    weights = root_weights(instrument, row["roots"])
    saved = None
    if anytime and len(weights)>8:
        boards, mass = representatives(row["roots"], weights, row["ply"]%2==0)
        report, policy = weighted_solver(engine, mass).decide(dict(row, roots=boards), view, end)
        if report["reason"] in COMPLETE:
            saved = report, policy, 8
    if monotonic()<end:
        report, policy = weighted_solver(engine, weights).decide(row, view, end)
        if report["reason"] in COMPLETE:
            return report, policy, len(weights)
        if saved is None:
            return report, policy, 0
    if saved:
        return saved
    return dict(reason="deadline", move=row["move"]), {}, 0


def main():
    design = read(HERE/"anytime-history-design.json")
    out = ROOT/"results"/design["id"]
    out.mkdir(exist_ok=False)
    write_new(out/"protocol.json", design)
    fixtures = ROOT/"results/local-fresh-reply-plans-2026-11-17-v1/private-fixtures.json"
    lib = ROOT/"results/local-history-reply-throughput-2026-11-17-v1/reply-throughput.so"
    engine = Options(lib, *model_paths())
    rows = []
    for i, case in enumerate(read(fixtures)):
        prior = tracker(case["side"]=="white")
        row, views = case["row"], case["views"]
        for view in views[:-2]:
            prior.observe(view)
        arms = {}
        import copy
        for label in (("fixed", "anytime") if i%2==0 else ("anytime", "fixed")):
            history = copy.deepcopy(prior)
            start = monotonic()
            for view in views[-2:]:
                history.observe(view)
            report, policy, tier = decide(engine, row, views[-1], history, start+.25, label=="anytime")
            elapsed = monotonic()-start
            assert report["move"]==row["move"] or report["move"] in safe_menu(row)
            arms[label] = dict(move=report["move"], reason=report["reason"], tier=tier,
                               complete=bool(tier) and elapsed<=.26, seconds=elapsed, table=policy)
        for view in views[-2:]:
            prior.observe(view)
        ref, policies, _ = decide(engine, row, views[-1], prior, monotonic()+8., False)
        assert ref["move"]==case["referenceMove"] and ref["reason"] in COMPLETE
        for a in arms.values():
            proposed = a.pop("table")
            move = ref["move"]
            if move in policies and a["move"]==move and move in proposed:
                available = proposed[move]
                a["bothPolicyMass"] = sum(w for k, (_,w) in policies[move].items() if k in available)
                a["changedPolicyMass"] = sum(w for k, (m,w) in policies[move].items() if k in available and available[k][0]!=m)
                a["unavailablePolicyMass"] = sum(w for k, (_,w) in policies[move].items() if k not in available)
        rows.append(dict(game=case["game"], ply=row["ply"], ordinary=row["move"], reference=ref["move"], **arms))
    n = len(rows)
    changed = [r for r in rows if r["ordinary"]!=r["reference"]]
    stats = {}
    for label in ("fixed","anytime"):
        stats[label] = dict(completed=sum(r[label]["complete"] for r in rows),
                            agree=sum(r[label]["move"]==r["reference"] for r in rows),
                            agreeOnReferenceChanges=sum(r[label]["move"]==r["reference"] for r in changed),
                            returnedEight=sum(r[label]["tier"]==8 for r in rows))
    a = stats["anytime"]
    passed = (a["completed"]>=.9*n and a["completed"]>stats["fixed"]["completed"] and a["agree"]>=.9*n
              and len(changed)>=4 and a["agreeOnReferenceChanges"]>=.75*len(changed))
    report = dict(passed=passed, positions=n, referenceChanges=len(changed), arms=stats, rows=rows,
                  pins={str(f.relative_to(ROOT)):sha(f) for f in (fixtures, lib, Path(__file__), HERE/"anytime-history-design.json")})
    write_new(out/"review.json", report)
    print(passed, n, len(changed), stats)


if __name__ == "__main__":
    with compute_slot("compare deep-first and fixed-width plans in the same wall budget"):
        main()
