"""Train an opponent-view reply table, lock private choices, then open referee labels."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.reply_frequency.policy import choose, context, forecast, infer
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard, fow_moves, observation, position_key

PLAN = ROOT / "benchmarks/plans/local-reply-frequency-2026-11-14-v1.json"


def digest(strings):
    return hashlib.sha256("|".join(strings).encode("ascii")).hexdigest()


def training(plan, out):
    records = {}
    pins = {}
    for filename in plan["manifests"]:
        p = ROOT / filename
        manifest = read(p)
        assert manifest["bothTop20"] and manifest["activeVersionsOnly"] and manifest["publicOnly"]
        pins[filename] = sha(p)
        for game in manifest["games"]:
            if game["id"] in records:
                assert records[game["id"]]["sha256"] == game["sha256"]
            records[game["id"]] = game
    hist = defaultdict(lambda: defaultdict(Counter))
    trajectories = set()
    testing = []
    split = {"train": [], "test": []}
    for game_id, entry in sorted(records.items()):
        path = ROOT / entry["path"]
        assert sha(path) == entry["sha256"]
        game = read(path)
        frames = game["frames"]
        trajectory = digest([f["move"] for f in frames[1:]])
        if trajectory in trajectories:
            continue
        trajectories.add(trajectory)
        test = int(trajectory, 16) % 5 == 0
        split["test" if test else "train"].append(game_id)
        if test:
            testing.append(path)
            continue
        for ply, (a, b) in enumerate(zip(frames[:20], frames[1:21])):
            who = "white" if ply % 2 == 0 else "black"
            key = context(who == "white", ply, a[who])
            hist[key][game[who + "PlayerId"]][b["move"]] += 1
    model = {k: [dict(v) for _, v in sorted(h.items())] for k, h in hist.items()
             if len(h) >= 3 and sum(v.total() for v in h.values()) >= 8}
    save(out / "table.json", model)
    save(out / "split.json", split)
    expect = []
    for p in testing:
        game = read(p)
        frames = game["frames"]
        board = FowBoard()
        for ply, (a, b) in enumerate(zip(frames[:20], frames[1:21])):
            view = a["white" if board.turn else "black"]
            assert observation(board, board.turn) == view
            k = context(board.turn, ply, view)
            if k in model:
                menu = [m.uci() for m in fow_moves(board)]
                pred = forecast(model[k], menu)[b["move"]]
                expect.append(math.log(pred * len(menu)))
            board.push_uci(b["move"])
    info = dict(uniqueIDs=len(records), uniqueTrajectories=len(trajectories), train=len(split["train"]),
                test=len(testing), contexts=len(model), coveredPublicTestMoves=len(expect),
                logLossGainVsUniform=fmean(expect) if expect else None, manifestHashes=pins)
    return model, info


def scan(folder, table):
    rep = read(folder / "replay.json")
    summary = read(folder / "summary.json")
    if summary["failure"]:
        return [], dict(forfeit=1)
    raw = [json.loads(s) for s in (folder / "candidate.jsonl").read_text().splitlines()]
    rows = [r for r in raw if r["ply"] <= 20]
    side = summary["color"]
    private = [frame[side] for frame in rep["frames"][:21]]
    found = []
    counts = Counter()
    for prev, row in zip(rows, rows[1:]):
        ply = row["ply"]
        assert rows[0]["ply"] == (side == "black") and ply == prev["ply"] + 2
        counts["transitions"] += 1
        post = infer(table, prev, row, private[ply-2:ply+1])
        if not post:
            continue
        boards, weights = post
        counts["eligible"] += 1
        pick = choose(row, boards, weights)
        if not pick:
            continue
        counts["examinedRisk"] += 1
        own = [r["move"] for r in rows if r["ply"] < ply]
        found.append(dict(game=summary["id"], opponent=summary["opponent"], side=side,
                          ply=ply, history=digest([side, *private[:ply+1], *own]),
                          boards=len(boards), belief=list(zip(row["roots"], weights)), **pick))
    return found, counts


def audit(rows, lookup, dev):
    counts = Counter()
    by_opp = defaultdict(Counter)
    switched = defaultdict(list)
    for r in rows:
        rep = read(lookup[r["game"]] / "replay.json")
        board = FowBoard()
        for f in rep["frames"][1:r["ply"]+1]:
            board.push_uci(f["move"])
        assert observation(board, board.turn) == rep["frames"][r["ply"]][r["side"]]
        if r["history"] == dev or r["primary"] == r["alternative"]:
            continue
        menu = {m.uci() for m in fow_moves(board)}
        assert {r["primary"], r["alternative"]} <= menu
        a, b = exposed(board, r["primary"]), exposed(board, r["alternative"])
        label = "rescue" if a and not b else "harm" if b and not a else "same"
        counts[label] += 1
        by_opp[r["opponent"]][label] += 1
        switched[r["history"]].append(dict(game=r["game"], ply=r["ply"], primary=r["primary"],
                                          alternative=r["alternative"], actual=label))
    return dict(counts=counts, opponents=by_opp, uniqueSwitchedHistories=len(switched), changes=switched,
                netPerHistory=(fmean(fmean((x["actual"]=="rescue")-(x["actual"]=="harm") for x in cases)
                                     for cases in switched.values()) if switched else None))


def run():
    plan = read(PLAN)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", plan)
    table, performance = training(plan, out)
    src = ROOT / plan["development"]
    development, _ = scan(src, table)
    target = next((r for r in development if r["ply"] == 6), None)
    rep = read(src / "replay.json")
    dev_side = "white"
    dev = digest([dev_side, *(f[dev_side] for f in rep["frames"][:7]),
                  *(rep["frames"][i]["move"] for i in (1, 3, 5))])
    assert target is None or target["history"] == dev
    rows, flow, files, pins = [], Counter(), {}, {}
    for arch in plan["validation"]:
        folders = sorted((ROOT / arch).glob("population-*/game"))
        assert len(folders) == 48
        for folder in folders:
            game_id = folder.parent.name
            assert game_id not in files
            files[game_id] = folder
            pins[str(folder.relative_to(ROOT))] = {f: sha(folder / f) for f in
                ("summary.json", "candidate.jsonl", "replay.json") if (folder / f).exists()}
            choices, covered = scan(folder, table)
            rows.extend(choices)
            flow.update(covered)
    save(out / "private-decisions.json", rows)
    save(out / "development.json", target)
    result = audit(rows, files, dev)
    counts = result["counts"]
    passed = (performance["logLossGainVsUniform"] is not None and performance["logLossGainVsUniform"] > 0
              and result["uniqueSwitchedHistories"] >= 8 and len(result["opponents"]) >= 2
              and counts["rescue"] > counts["harm"] and result["netPerHistory"] > 0)
    for name, checks in pins.items():
        assert all(sha(ROOT / name / f) == d for f, d in checks.items())
    save(out / "inputs.json", pins)
    save(out / "result.json", dict(public=performance, validationGames=len(files), flow=flow,
         tableSha256=sha(out/"table.json"), privateSelectionsSha256=sha(out/"private-decisions.json"),
         sourceHashes={p.name:sha(p) for p in (PLAN,Path(__file__),Path(__file__).with_name("policy.py"))},
         developmentHistory=dev, developmentAction=target and target["alternative"], audit=result, passed=passed))
    print(performance, flow, dict(counts), result["uniqueSwitchedHistories"], passed)


if __name__ == "__main__":
    with compute_slot("fit public reply frequencies and evaluate private archival decisions"):
        run()
