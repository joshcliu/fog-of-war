"""Replay private histories and compare new defensive samples on the frozen Linux ledger."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
PAYLOAD = ROOT/"results/sketch5-submission-composition-2026-11-13-v1/package"
sys.path[:0] = [str(PAYLOAD/"correctness/native"), str(PAYLOAD/"correctness/source/src"),
                str(PAYLOAD/"runtime/site-packages"), str(PAYLOAD),
                str(PAYLOAD/"vendor/mit-starter"), str(ROOT)]
import chess
from referee import FowBoard, observation, fow_moves
from benchmarks.defensive_time.probe import compare, warning
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    with path.open("x") as handle:
        json.dump(data, handle, allow_nan=False, indent=2)


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def eligible(row):
    if not warning(row):
        return "no warning"
    if row["inputClockSeconds"] < 15:
        return "under clock reserve"
    size = row["currentWorlds"]
    used = row["kingGuard"]["worlds"]
    if size == used:
        return "already scanned every retained board"
    if size-used < 256:
        return "under 256 new boards"
    if not row["kingGuard"].get("values"):
        return "missing search values"
    return "probe"


def decisions(views, rows, white, seed):
    reports = {}
    wanted = [p for p, r in rows.items() if eligible(r)=="probe"]
    if not wanted:
        return reports
    history = PrivateHistory(white)
    ledger = LedgerEnumerator(white, seed)
    for ply, view in enumerate(views[:max(wanted)+1]):
        obs = history.accept(view)
        if ply:
            own = chess.Move.from_uci(rows[ply-1]["move"]) if ply-1 in rows else None
            ledger.append(own, obs)
        if ply not in rows:
            continue
        row = rows[ply]
        # Replay the original work slices. Native scheduling can yield inside a
        # cursor on a deadline. Check published support and guard before use.
        for s in row["slices"]:
            work = s["steps"]
            if work:
                done = ledger.native.advance(1., work)
                if done < work and not ledger.native.finished():
                    raise RuntimeError("One-second replay slice failed to finish recorded work")
        if ply not in wanted:
            continue
        assert history.ply==row["ply"]==row["endpoint"] and ledger.digest==row["digest"]
        if ledger.size != row["currentWorlds"]:
            reports[ply] = dict(status="different support size", reconstructed=ledger.size)
        elif set(row["kingGuard"]["counts"]) != {m.uci() for m in history.legal_moves()}:
            raise ValueError("Private legal action set differs")
        else:
            reports[ply] = compare(ledger, row, white, seed)
    return reports


def factual_labels(replay, white, rows, reports):
    board = FowBoard()
    for ply, frame in enumerate(replay["frames"][:-1]):
        action = replay["frames"][ply+1]["move"]
        if (board.turn == white):
            row = rows[ply]
            assert row["move"]==action and observation(board, white)==frame["white" if white else "black"]
            case = reports.get(ply, {})
            if case.get("status") == "measured":
                actions = {action} | {r["move"] for r in case["arms"].values()}
                legal = {m.uci() for m in fow_moves(board)}
                assert actions<=legal
                labels = {}
                for a in sorted(actions):
                    board.push_uci(a)
                    labels[a] = bool(board.king(not white) is not None
                                     and board.is_attacked_by(not white, board.king(white)))
                    board.pop()
                case["actualExposed"] = labels
        board.push_uci(action)


def run_one(arg):
    folder, item, output = arg
    start = monotonic()
    rows = {r["ply"]:r for r in map(json.loads, (folder/"candidate.jsonl").read_text().splitlines())}
    assert len(rows) == len((folder/"candidate.jsonl").read_text().splitlines())
    side = item["color"]
    replay = read(folder/"replay.json")
    expected = range(0 if side=="white" else 1, len(replay["frames"])-1, 2)
    assert set(rows) == set(expected)
    counts = Counter(eligible(r) for r in rows.values())
    # Analysis receives a private observation list, archived own actions and private telemetry.
    reports = decisions([f[side] for f in replay["frames"]], rows, side=="white", item["seed"])
    assert len(reports)==counts["probe"]
    for ply, case in reports.items():
        row=rows[ply]
        case.update(ply=ply, size=row["currentWorlds"], original=row["move"],
                    originalRisk=row["kingGuard"]["counts"][row["move"]], clock=row["inputClockSeconds"])
    factual_labels(replay, side=="white", rows=rows, reports=reports)
    record=dict(game=item["id"], seed=item["seed"], side=side, opponent=item["opponent"],
                turns=len(rows), eligibility=dict(counts), cases=list(reports.values()),
                seconds=monotonic()-start)
    save(output/(item["id"]+".json"),record)
    return record


def main(plan):
    from benchmarks.compute_slot import compute_slot
    from collections import defaultdict
    import fow_rust
    assert Path(fow_rust.__file__).resolve().is_relative_to(PAYLOAD/"correctness/native")
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        for key,pin in plan["hashes"].items():
            assert digest(ROOT/key)==pin,key
        manifest=read(PAYLOAD/"package-manifest.json")
        for name,meta in manifest["files"].items():
            assert digest(PAYLOAD/name)==meta["sha256"], name
        cases=[]
        for src,number in plan["cohorts"].items():
            base=ROOT/"results"/src
            settings=read(base/"protocol.json")
            normal=[i for i in settings["games"] if i["stage"]=="population"]
            assert len(normal)==number
            for item in normal:
                folder=base/item["id"]/"game"
                assert read(folder/"audit.json")["passed"]
                cases.append((folder,item,out))
        save(out/"resources.json",dict(affinity=sorted(os.sched_getaffinity(0)),workers=plan["workers"],
                                      threadsPerProcess=1,gpus=0))
        with ProcessPoolExecutor(max_workers=plan["workers"]) as pool:
            records=list(pool.map(run_one,cases,chunksize=1))
        eligibility=Counter()
        statuses=Counter()
        metrics=defaultdict(Counter)
        for r in records:
            eligibility.update(r["eligibility"])
            for x in r["cases"]:
                statuses[x["status"]]+=1
                if x["status"]!="measured":
                    continue
                native=x["actualExposed"][x["native"]]
                for arm,a in x["arms"].items():
                    exposed=x["actualExposed"][a["move"]]
                    m=metrics[arm]
                    m["completed"]+=a["completed"]
                    m["switched"]+=a["move"]!=x["native"]
                    m["prevented"]+=int(native and not exposed)
                    m["introduced"]+=int(not native and exposed)
        save(out/"summary.json",dict(games=len(records),eligibility=eligibility,diagnostics=statuses,arms=metrics))
        print(json.dumps(read(out/"summary.json")),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    main(read(parser.parse_args().plan))
