"""One executable continuation per pair of private observations, inspired by bridge."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.policy import pursue
from benchmarks.private_reply_value.probe import capture_choice
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT/'benchmarks/plans/local-shared-defense-2026-11-14-v1.json'


def ending(board, side):
    game = outcome(board, Counter())
    if game is None:
        return None
    result = game[0]
    return 0.5 if result == "1/2-1/2" else float((result == "1-0") == side)


def evaluate(roots, side, current_view, own, style):
    groups = defaultdict(list)
    finished = 0.
    for fen in roots:
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == current_view
        board.push_uci(own)
        value = ending(board, side)
        if value is not None:
            finished += value
            continue
        after_own = observation(board, side)
        other_view = observation(board, not side)
        menu = [m.uci() for m in fow_moves(board)]
        reply = pursue(other_view, not side, menu) if style == "pressure" else capture_choice(other_view, menu)
        board.push_uci(reply)
        value = ending(board, side)
        if value is not None:
            finished += value
            continue
        key = (after_own, observation(board, side))
        utilities = {}
        for move in fow_moves(board):
            board.push(move)
            value = ending(board, side)
            utilities[move.uci()] = 1. if value is None else value
            board.pop()
        groups[key].append(utilities)
    shared = clairvoyant = finished
    for vecs in groups.values():
        menu = vecs[0].keys()
        assert all(v.keys() == menu for v in vecs)
        shared += max(sum(v[m] for v in vecs) for m in menu)
        clairvoyant += sum(max(v.values()) for v in vecs)
    assert shared <= clairvoyant <= len(roots)
    return dict(shared=shared/len(roots), perWorld=clairvoyant/len(roots),
                groups=len(groups), multiRootGroups=sum(len(v)>1 for v in groups.values()),
                sharedWorlds=sum(len(v) for v in groups.values() if len(v)>1))


def main():
    plan = read(PLAN)
    base = read(ROOT/plan["input"])
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    evidence = []
    for case in base["cases"].values():
        d = ROOT/base["discovery"]/case["id"]
        side = case["side"]
        actor = read(d/(side+"-private.json"))
        live_path = d/(side+".jsonl")
        row, = [r for r in map(json.loads,live_path.read_text().splitlines()) if r["ply"]==case["ply"]]
        assert row["move"]==case["actions"][0] and actor["side"]==side and len(actor["observations"])==case["ply"]+1
        start = perf_counter()
        roots = row["roots"]
        scores = {style:[evaluate(roots,side=="white",actor["observations"][-1],a,style) for a in case["actions"]]
                  for style in ("capture","pressure")} if roots else {}
        choices = {method: bool(scores) and all(pair[1][method]-pair[0][method] >= 1/32 for pair in scores.values())
                   for method in ("perWorld","shared")}
        evidence.append(dict(parent=case["index"], actions=case["actions"], roots=len(roots), sourceSha=sha(live_path),
                             historySha=sha(d/(side+"-private.json")), seconds=perf_counter()-start, scores=scores, choices=choices))
    # All candidate choices are frozen before any terminal scores are loaded.
    save(out/"choices.json",evidence)
    ledger = {}
    hashes = {}
    for job in base["jobs"]:
        path = ROOT/base["output"]/f"branch-{job['index']:04d}"/"result.json"
        result = read(path)
        assert result["job"] == job and result["status"]=="complete"
        side = base["cases"][str(job["parent"])]["side"]
        y = result["result"]
        assert y in ("1-0","0-1","1/2-1/2")
        k = job["parent"],job["opponent"],job["repeat"],job["action"]
        assert k not in ledger
        ledger[k] = .5 if y=="1/2-1/2" else float((y=="1-0")== (side=="white"))
        hashes[str(job["index"])] = sha(path)
    assert len(ledger)==672 and len(evidence)==42
    summary = {}
    for method in ("perWorld","shared"):
        totals = {}
        for opp in ("release","misty-resolve"):
            pairs = [(ledger[r["parent"],opp,i,0],ledger[r["parent"],opp,i,int(r["choices"][method])])
                     for r in evidence for i in (2,3)]
            totals[opp] = dict(comparisons=len(pairs), original=sum(v[0] for v in pairs), selected=sum(v[1] for v in pairs))
        summary[method]=dict(switches=sum(r["choices"][method] for r in evidence), terminal=totals)
    differences = sum(r["choices"]["perWorld"]!=r["choices"]["shared"] for r in evidence)
    detail = [score for r in evidence for pair in r["scores"].values() for score in pair]
    passed = bool(summary["shared"]["switches"]>=4 and differences and
                  all(x["selected"]>x["original"] for x in summary["shared"]["terminal"].values()))
    result = dict(summary=summary,choiceDisagreements=differences, parents=len(evidence),
        actionStyleEvaluations=len(detail), evaluationsWithPositiveFusionGap=sum(r["perWorld"]>r["shared"] for r in detail),
        multiRootGroups=sum(r["multiRootGroups"] for r in detail), maxGap=max(r["perWorld"]-r["shared"] for r in detail),
        passed=passed, sourceSha=sha(Path(__file__)), protocolSha=sha(PLAN), choicesSha=sha(out/"choices.json"),
        returnsProtocolSha=sha(ROOT/plan["input"]))
    save(out/"branch-hashes.json",hashes)
    save(out/"result.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("Bridge shared-defense action diagnostic on archived terminal branches"):
        main()
