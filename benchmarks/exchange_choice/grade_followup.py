"""Audit sealed lookahead, then compare against terminal points and later captures."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.followup_rollout import is_other_capture
from benchmarks.exchange_choice.register_followup import ID, SOURCES
from benchmarks.submission_composition.study import read, save, sha


def capture_label(spec, row):
    frames = read(ROOT/spec["replay"])["frames"]
    ply = row["ply"]
    assert frames[ply+1]["move"] == row["actions"][0]
    if ply+3 >= len(frames):
        return 0, "ended early"
    board = FowBoard()
    for f in frames[1:ply+2]:
        board.push_uci(f["move"])
    reply = chess.Move.from_uci(frames[ply+2]["move"])
    last_capture = reply.to_square if board.is_capture(reply) else None
    board.push(reply)
    follow = chess.Move.from_uci(frames[ply+3]["move"])
    other = is_other_capture(board, follow, last_capture)
    # Recover the captured square independently from board occupancy changes.
    enemy = set(chess.scan_forward(board.occupied_co[not board.turn]))
    board.push(follow)
    after = set(chess.scan_forward(board.occupied_co[board.turn]))
    assert bool(other) == bool((enemy-after)-{last_capture})
    return int(other), "live"


def audited_points():
    table = defaultdict(lambda: defaultdict(lambda:[0.,0.]))
    source_receipts = {}
    for name, (study, _) in SOURCES.items():
        plan = read(ROOT/f"benchmarks/plans/sketch5-{study}-v1.json")
        archive = ROOT/plan["output"]
        audit = (ROOT/"results/local-exchange-choice-failure-review-2026-11-18-v1/review.json"
                 if name=="exchange" else archive/"challenger-review.json")
        receipt = read(audit)
        if name == "exchange":
            assert receipt["games"] == 256 and not receipt["eligibleForGames"]
        else:
            assert len(receipt["branches"]) == 80
        source_receipts[name] = sha(audit)
        for j in plan["jobs"]:
            c = plan["cases"][str(j["parent"])]
            result = read(archive/f"branch-{j['index']:04d}"/"result.json")
            assert result["job"] == j
            side = c["side"] == "white"
            point = {"1-0":float(side), "0-1":float(not side), "1/2-1/2":.5}[result["result"]]
            table[f"{name}-{j['parent']}"][j["opponent"]][j["action"]] += point
    return table, source_receipts


def interval(deltas, seed):
    values = np.array(deltas)
    draw = np.random.default_rng(seed).integers(len(values), size=(20000,len(values)))
    return np.quantile(values[draw].mean(axis=1), [.025,.975]).tolist()


def main():
    directory = ROOT/"results"/ID
    plan_path = ROOT/f"benchmarks/plans/{ID}.json"
    p = read(plan_path)
    assert p == read(directory/"protocol.json")
    receipt = read(directory/"receipt.json")
    assert receipt["plan"] == sha(plan_path) and receipt["forecasts"] == sha(directory/"forecasts.json")
    assert all(sha(ROOT/k)==v for k,v in {**p["hashes"], **p["remoteHashes"]}.items())
    cases = {s["id"]:s for s in p["cases"]}
    records = read(directory/"forecasts.json")
    assert len(records)==len(cases) and {r["id"] for r in records} == set(cases)
    method = p["method"]
    outcomes, audits = audited_points()
    terminal = []
    transfer = []
    for row in records:
        spec = cases[row["id"]]
        if row["status"] != "sealed":
            assert spec["group"] == "forecast"
            continue
        for prefix in row["scores"].values():
            assert len(prefix) == method["draws"] and all(0 <= x <= 1 for q in prefix for x in q["values"])
            assert all(a["seconds"]<=b["seconds"] for a,b in zip(prefix,prefix[1:]))
        if spec["group"]=="forecast":
            label, status = capture_label(spec,row)
            prediction = row["scores"]["4"][-1]["followup"][0]
            assert 0 <= prediction <= 1
            transfer.append(dict(id=row["id"],seed=spec["seed"],label=label,prediction=prediction,status=status))
            continue
        entry = dict(id=row["id"],group=spec["group"],seed=spec["seed"],actions=row["actions"],
                     points=outcomes[row["id"]],ply=row["ply"])
        assert len(entry["points"]) == 2
        for h, arm in (("2","short"),("4","long")):
            prefixes = row["scores"][h]
            timely = [x for x in prefixes if x["seconds"] <= method["seconds"]]
            def pick(r):
                return int(r["values"][1]-r["values"][0] > method["margin"])
            entry[arm] = pick(timely[-1]) if timely else 0
            entry[arm+"Unlimited"] = pick(prefixes[-1])
            entry[arm+"Draws"] = len(timely)
            entry[arm+"Seconds"] = prefixes[-1]["seconds"]
        terminal.append(entry)
    assert len({r["seed"] for r in terminal}) == len(terminal)
    cells = defaultdict(Counter)
    gaps = defaultdict(list)
    for r in terminal:
        for opp, scores in r["points"].items():
            cell = cells[r["group"]+"/"+opp]
            cell["possible"] += 2
            cell["native"] += scores[0]
            for arm in ("short","long","shortUnlimited","longUnlimited"):
                cell[arm] += scores[r[arm]]
        for comparison, ix in (("native",0),("twoPly",r["short"])):
            gaps[comparison].append(np.mean([points[r["long"]]-points[ix] for points in r["points"].values()])/2)
    bands = {k:dict(mean=np.mean(v),paired95=interval(v,method["seed"])) for k,v in gaps.items()}
    brier = defaultdict(list)
    for r in transfer:
        other = [a["label"] for a in transfer if a["seed"]!=r["seed"]]
        prior = np.mean(other)
        r["prior"] = float(prior)
        for key,forecast in (("model",r["prediction"]),("prior",prior)):
            r[key+"SquaredError"] = (r["label"]-forecast)**2
        brier[r["seed"]].append(r["priorSquaredError"]-r["modelSquaredError"])
    # Ratio bootstrap permits different numbers of eligible positions per seed.
    seeds = sorted(brier)
    draw = np.random.default_rng(method["seed"]).integers(len(seeds),size=(20000,len(seeds)))
    sums=np.array([sum(brier[s]) for s in seeds])
    sizes=np.array([len(brier[s]) for s in seeds])
    brier_ci=np.quantile(sums[draw].sum(1)/sizes[draw].sum(1),[.025,.975]).tolist()
    stats = dict(forecasts=len(transfer),seeds=len(seeds),events=sum(r["label"] for r in transfer),
                 endedBeforeNextMove=sum(r["status"]!="live" for r in transfer),
                 modelBrier=np.mean([r["modelSquaredError"] for r in transfer]),
                 prevalenceBrier=np.mean([r["priorSquaredError"] for r in transfer]),
                 meanProbability=np.mean([r["prediction"] for r in transfer]),improvement95=brier_ci)
    timing = {}
    for name in ("short","long"):
        timing[name] = dict(fullDrawsWithinBudget=sum(r[name+"Draws"]==method["draws"] for r in terminal),
                            anyWithinBudget=sum(r[name+"Draws"]>0 for r in terminal),
                            medianFullSeconds=np.median([r[name+"Seconds"] for r in terminal]),
                            switches=sum(r[name] for r in terminal))
    passed = (timing["long"]["switches"]>=4 and all(min(c["long"]-c[k] for k in ("short","native"))>=0 for c in cells.values())
              and all(b["paired95"][0]>0 for b in bands.values()) and brier_ci[0]>0)
    report = dict(seal=receipt,gradeSha256=sha(Path(__file__)),audits=audits,cells=cells,paired=bands,transfer=stats,timing=timing,
                  matchedChoiceDisagreements=sum(r["short"]!=r["long"] for r in terminal),
                  fullWorkChoiceDisagreements=sum(r["shortUnlimited"]!=r["longUnlimited"] for r in terminal),
                  passed=bool(passed), positions=terminal, transferCases=transfer,
                  omitted=[r["id"] for r in records if r["status"]!="sealed"])
    destination = ROOT/"results"/(ID.replace("sketch5-","local-")+"-review.json")
    if destination.exists():
        assert read(destination)==report
    else:
        save(destination,report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("positions","transferCases","audits","seal")}))


if __name__=="__main__":
    with compute_slot("independently grade private lookahead and subsequent own captures"):
        main()
