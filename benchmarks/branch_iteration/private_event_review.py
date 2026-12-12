"""Score sealed expert and learned decisions after the independent private-wire audit."""
from collections import Counter, defaultdict
from itertools import combinations, islice
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.branch_iteration.population_return_review import bounds
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves, observation


def record(path, value):
    if path.exists():
        assert read(path) == value, path
    else:
        save(path, value)


def response(board, white, first_moves):
    if len(first_moves) < 3:
        return dict(event=0, views=[], legal=[])
    board = board.copy(stack=False)
    board.push_uci(first_moves[0])
    after = observation(board, white)
    board.push_uci(first_moves[1])
    reply = observation(board, white)
    own = "PNBRQK" if white else "pnbrqk"
    enemy = own.swapcase()
    if sum(p in own for p in reply) < sum(p in own for p in after):
        event = 1
    elif any(a != b and (a in enemy or b in enemy) for a, b in zip(after, reply, strict=True)):
        event = 2
    else:
        event = 3
    return dict(event=event, views=[after, reply], legal=sorted(m.uci() for m in fow_moves(board)))


def branch_records(plan, folder):
    cases = plan["cases"]
    boards = {i: position(plan, c)[0] for i, c in cases.items()}
    records = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for job in plan["jobs"]:
        i = str(job["parent"])
        case = cases[i]
        move = case["actions"][job["action"]]
        branch = folder / f"branch-{job['index']:04d}"
        result = read(branch / "result.json")
        assert result["job"] == job and result["status"] == "complete"
        with (branch / "moves.jsonl").open() as stream:
            line = [json.loads(s)["move"] for s in islice(stream, 3)]
        assert line[0] == move and len(line) == min(result["plies"], 3)
        white = case["side"] == "white"
        points = {"1/2-1/2": .5, "1-0": float(white), "0-1": float(not white)}[result["result"]]
        bucket = records[case["id"]][job["opponent"]][move]
        assert job["repeat"] not in bucket
        bucket[job["repeat"]] = dict(points=points, line=line, branch=branch.name,
                                     **response(boards[i], white, line))
    for case in cases.values():
        for defender in plan["opponents"]:
            arms = records[case["id"]][defender]
            assert set(arms) == set(case["actions"])
            assert all(set(repeats) == set(range(plan["repeats"])) for repeats in arms.values())
    return records


def followup_pairs(records):
    """Compare what the same continuation bot plays after the same forced move."""
    counts = defaultdict(Counter)
    for gid, defenders in records.items():
        left, right = defenders.values()
        for move in left:
            outcomes = [(defender, row) for defender, moves in defenders.items() for row in moves[move].values()]
            assert len(left[move]) == len(right[move]) >= 2
            for (d, a), (e, b) in combinations(outcomes, 2):
                cohort = "withinDefender" if d == e else "betweenDefenders"
                if not a["views"] or not b["views"]:
                    counts[cohort + "/atLeastOneTerminal"]["pairs"] += 1
                    continue
                category = "differentEvent"
                if a["views"] == b["views"]:
                    category = "identicalViews"
                    assert a["legal"] == b["legal"]
                elif a["event"] == b["event"]:
                    category = "differentViewsSameEvent"
                row = counts[cohort + "/" + category]
                row["pairs"] += 1
                move_a, move_b = a["line"][2], b["line"][2]
                assert move_a in a["legal"] and move_b in b["legal"], gid
                if move_a != move_b:
                    row["differentFollowup"] += 1
                    if move_a in b["legal"] and move_b in a["legal"]:
                        row["differentDespiteBothLegal"] += 1
    return {k: dict(v) for k, v in sorted(counts.items())}


def compare(cases, records, picks, baseline, defender):
    score = Counter()
    pairs = []
    switches = 0
    for case in cases.values():
        gid = case["id"]
        outcomes = records[gid][defender]
        a, b = outcomes[picks[gid]], outcomes[baseline[gid]]
        switches += int(picks[gid] != baseline[gid])
        points = [v["points"] for v in a.values()]
        score.update(points)
        gain = sum(v["points"] - b[i]["points"] for i, v in a.items())
        pairs.append((case["originSeed"], gain / len(points)))
    stats = bounds(pairs)
    return dict(wins=score[1.], draws=score[.5], losses=score[0.],
                points=score[1.] + .5 * score[.5], switches=switches, meanGain=stats["meanGain"],
                paired95=stats["paired95"], independentFamilies=stats["families"])


def evaluate(protocol_path):
    protocol = read(protocol_path)
    out = ROOT / protocol["output"]
    plan = read(ROOT / protocol["expertProtocol"])
    parent = ROOT / plan["output"]
    official = read(parent / "independent-review.json")
    wire = read(parent / "wire-review.json")
    assert official == read(parent / "review.json")
    assert wire["privateBranches"] == len(plan["jobs"]) == official["distinctTerminalGames"]
    assert wire["cleanExits"] == 2 * len(plan["jobs"])
    seal = read(out / "freeze.json")
    assert seal["protocol"] == sha(protocol_path)
    assert seal["decisionsSha256"] == sha(out / "choices.json")
    assert seal["simulation"]["data"] == sha(out / "imagined-views.json")
    cases = plan["cases"]
    records = branch_records(plan, parent)
    choices = read(out / "choices.json")
    policies = {name: {c["id"]: c["policy"][role] for c in cases.values()}
                for name, role in (("native", "native"), ("expert", "diverse"), ("prior", "one"))}
    role_review = {}
    comparisons = {}
    diag = {}
    for defender in plan["opponents"]:
        roles = {f"{a}-vs-{b}": compare(cases, records, policies[a], policies[b], defender)
                 for a, b in (("native", "native"), ("expert", "native"), ("prior", "native"), ("expert", "prior"))}
        for role, official_role in (("native", "native"), ("prior", "one"), ("expert", "diverse")):
            assert roles[role + "-vs-native"]["points"] == official["scores"][defender]["points"][official_role]
        role_review[defender] = roles
        comparisons[defender] = {}
        diag[defender] = {}
        for fit, panel in choices.items():
            assert set(panel) == set(policies["native"])
            moves = {k: {gid: row["picks"][k] for gid, row in panel.items()}
                     for k in ("direct", "afterstate", "uniform", "planner")}
            result = {k: compare(cases, records, picks, policies["native"], defender) for k, picks in moves.items()}
            result["planner-vs-direct"] = compare(cases, records, moves["planner"], moves["direct"], defender)
            assert result["planner"]["switches"] == seal["changes"][fit]["planner"]
            comparisons[defender][fit] = result
            supported = 0
            n = 0
            model_loss, world_loss = [], []
            observed = Counter()
            for gid, row in panel.items():
                for move, support in row["support"].items():
                    counts = np.array(support["counts"])
                    mass = np.array(support["mass"])
                    for outcome in records[gid][defender][move].values():
                        y = outcome["event"]
                        target = np.eye(4)[y]
                        model_loss.append(float(np.square(mass - target).sum()))
                        world_loss.append(float(np.square(counts / counts.sum() - target).sum()))
                        observed[y] += 1
                        supported += int(counts[y] > 0)
                        n += 1
            diag[defender][fit] = dict(distinctBranches=n, eventWithPhysicalSupport=supported,
                                      realizedEvents={str(k): v for k, v in sorted(observed.items())},
                                      eventBrier=float(np.mean(model_loss)), uniformWorldBrier=float(np.mean(world_loss)))
    expert_gate = all(official["scores"][d]["comparisons"]["native"]["paired95"][0] > 0 for d in plan["opponents"])
    prior_gate = all(t["prior-vs-native"]["paired95"][0] > 0 for t in role_review.values())
    decision_gate = seal["changes"]["primary"]["planner"] >= 4 and all(
        d["primary"]["planner"]["paired95"][0] > 0 and d["primary"]["planner-vs-direct"]["meanGain"] > 0
        and d["replica"]["planner"]["meanGain"] >= 0 for d in comparisons.values())
    receipt = dict(protocol=sha(protocol_path), decisions=seal["decisionsSha256"], audit=sha(parent / "wire-review.json"),
                   scorer=sha(Path(__file__)))
    record(parent / "role-review.json", dict(scores=role_review, expertTeacherGate=expert_gate,
                                             neuralTeacherGate=prior_gate, receipt=receipt))
    report = dict(scores=comparisons, calibration=diag, followupPairs=followup_pairs(records),
                  forecastGate=seal["forecastGate"], decisionGate=decision_gate,
                  fullGameScreen=decision_gate and seal["forecastGate"], receipt=receipt)
    record(out / "terminal-review.json", report)
    following = []
    for gid, defenders in records.items():
        for defender, moves in defenders.items():
            for move, repeats in moves.items():
                for repeat, item in repeats.items():
                    if item["views"]:
                        following.append(dict(id=gid, defender=defender, repeat=repeat, move=move,
                                              views=item["views"], legal=item["legal"], event=item["event"],
                                              target=item["line"][2], branch=item["branch"]))
    record(out / "followup-decisions.json", following)
    print(json.dumps(dict(teacher=role_review, primary={d:v["primary"] for d,v in comparisons.items()},
                          decisionGate=decision_gate, forecastGate=seal["forecastGate"])))


if __name__ == "__main__":
    with compute_slot("score frozen expert, imitation and private-event search choices"):
        evaluate(Path(sys.argv[1]).resolve())
