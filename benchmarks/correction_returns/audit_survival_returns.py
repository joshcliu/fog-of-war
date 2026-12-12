"""Replay all intervention branches and separate immediate rescues from surviving lines."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import fow_moves, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/sketch5-survival-continuations-2026-11-14-v1.json"


def bounds(end, side):
    if end is None:
        return (0., 1.)
    result = end[0]
    points = .5 if result == "1/2-1/2" else float((result == "1-0") == (side == "white"))
    return (points, points)


def audit():
    plan = read(PLAN)
    folder = ROOT / plan["output"]
    assert plan == read(folder / "protocol.json")
    published = read(folder / "comparison.json")
    pins = read(folder / "pins.json")
    assert all(pins[k] == v for k, v in {**plan["hashes"], **plan["remoteHashes"]}.items())
    cases = {}
    predicted = {row["game"]:row for row in read(ROOT/"results/local-survival-first-step-2026-11-14-v1/decisions.json")}
    for case in plan["cases"].values():
        parent = ROOT / plan["discovery"] / case["id"]
        for path in parent.glob("*.json"):
            assert sha(path) == pins[str(path.relative_to(ROOT))]
        cases[case["index"]] = position(plan, case)
    table = {}
    receipts = {}
    endings, sources, failures = Counter(), Counter(), Counter()
    for job in plan["jobs"]:
        branch = folder / f"branch-{job['index']:04d}"
        result = read(branch/"result.json")
        assert result["job"] == job and read(branch/"execution/execution.json")["returncode"] == 0
        for seat in ("white","black"):
            rc = read(branch/seat/"exit.json")["returncode"]
            if rc:
                failures[str(rc)] += 1
        parent, opponent, repeat, arm = (job[k] for k in ("parent","opponent","repeat","action"))
        case = plan["cases"][str(parent)]
        initial, counts, original_clocks, private = cases[parent]
        board, reps, clocks = initial.copy(stack=False), counts.copy(), original_clocks.copy()
        key = (parent,opponent,repeat)
        receipt = {seat: digest({k:prefix[k] for k in ("observations","ownMoves")})
                   for seat,prefix in private.items()}
        assert all(result["receipt"][seat]["history"] == receipt[seat] for seat in receipt)
        assert receipts.setdefault(key,(job["seed"],result["receipt"])) == (job["seed"],result["receipt"])
        with (branch/"moves.jsonl").open() as handle:
            moves = list(map(json.loads,handle))
        assert moves and len(moves) == result["plies"]
        first = moves[0]
        assert (first["move"],first["elapsed"],first["source"]) == (case["actions"][arm],case["rootSeconds"],"forced")
        for i, event in enumerate(moves):
            assert outcome(board, reps) is None
            turn = int(not board.turn)
            spent = event["elapsed"]
            assert 0 <= spent < clocks[turn]
            clocks[turn] += 2. - spent
            assert all(abs(actual - recorded) < 1e-7 for actual,recorded in zip(clocks,event["clocks"],strict=True))
            move = chess.Move.from_uci(event["move"])
            assert move in fow_moves(board)
            board.push(move)
            reps[position_key(board)] += 1
            sources[event["source"]] += 1
            if i == 0:
                end = outcome(board,reps)
                expected = predicted[case["originGame"]]
                assert expected["actions"] == case["actions"] and expected["ply"] == case["ply"]
                label = "live" if end is None else {0.:"loss",.5:"draw",1.:"win"}[bounds(end,case["side"])[0]]
                assert label == expected["labels"][arm]
        end = outcome(board,reps)
        assert clocks == result["clocks"] and (result["result"],result["reason"]) == (
            end if end is not None else ("*","suffix ply limit"))
        assert result["status"] == ("complete" if end else "censored")
        assert end or len(moves) == plan["maxSuffixPlies"]
        assert (*key, arm) not in table
        table[(*key,arm)] = bounds(end,case["side"])
        endings[result["reason"]] += 1
    assert len(table) == 424 and len(receipts) == 212
    summary = {}
    for opponent in ("release","misty-resolve"):
        strata, families = defaultdict(Counter), defaultdict(list)
        arms = [[0.,0.],[0.,0.]]
        for case in plan["cases"].values():
            group = " to ".join(predicted[case["originGame"]]["labels"])
            for repeat in range(2):
                a,b = (table[(case["index"],opponent,repeat,i)] for i in (0,1))
                for total,pair in zip(arms,(a,b)):
                    total[0] += pair[0]
                    total[1] += pair[1]
                gain = b[0]-a[1]
                strata[group].update(pairs=1, originalPointsLower=a[0], alternativePointsLower=b[0], gainLower=gain)
                families[case["originOpponent"],case["originSeed"]].append(gain)
        assert len(families) == 44
        published_arm = published["opponents"][opponent]
        assert arms == [published_arm["originalPointBounds"],published_arm["alternativePointBounds"]]
        groups = list(families.values())
        rng = random.Random(2112008101)
        sample = [rng.choices(groups,k=len(groups)) for _ in range(5000)]
        draws = sorted(sum(map(sum,g))/sum(map(len,g)) for g in sample)
        interval = [draws[124],draws[4874]]
        gain = sum(s["gainLower"] for s in strata.values())
        assert published_arm["conservativePointGain"] == gain and published_arm["pairedMeanGainInterval"] == interval
        assert published_arm["passed"] == (gain > 0 and interval[0] > 0)
        summary[opponent] = dict(originalPoints=arms[0],alternativePoints=arms[1],gainLower=gain,interval=interval,firstStepGroups=strata)
    assert published["passed"] == all(r["gainLower"]>0 and r["interval"][0]>0 for r in summary.values())
    report=dict(branches=len(table),pairs=len(receipts),terminalReasons=endings,moveSources=sources,
                actorNonzeroExits=failures,opponents=summary,gatePassed=published["passed"],
                protocolSha=sha(PLAN),comparisonSha=sha(folder/"comparison.json"),auditSourceSha=sha(Path(__file__)))
    save(ROOT / "results/survival-terminal-independent-review-2026-11-14.json",report)
    print(json.dumps(report))


if __name__ == "__main__":
    with compute_slot("independent replay of private survival interventions"):
        audit()
