"""Measure how the frozen learner follows through after a native teacher intervention."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves, observation, outcome, position_key

NAME = "sketch5-student-correction-returns-2026-11-16-v1"


def leaves_king_en_prise(board, move):
    us = board.turn
    board.push(move)
    danger = board.king(not us) is not None and board.is_attacked_by(not us,board.king(us))
    board.pop()
    return danger


def replay(plan,root,job):
    folder = root/f"branch-{job['index']:04d}"
    result = read(folder/"result.json")
    assert result["status"] == "complete" and result["job"] == job
    case = plan["cases"][str(job["parent"])]
    board,reps,clocks,_ = position(plan,case)
    events = [json.loads(l) for l in (folder/"moves.jsonl").open()]
    assert len(events) == result["plies"] and events
    assert events[0]["move"] == case["actions"][job["action"]]
    side = case["side"] == "white"
    threatened,first,final = 0,None,None
    for i,event in enumerate(events):
        assert outcome(board,reps) is None
        move = board.parse_uci(event["move"])
        assert move in fow_moves(board)
        if board.turn == side:
            danger = leaves_king_en_prise(board,move)
            threatened += int(danger)
            if danger and first is None:
                first = i
            if i+1 == len(events) and danger:
                view = observation(board,side)
                escape_count = sum(not leaves_king_en_prise(board,m) for m in fow_moves(board))
                board.push(move)
                attackers = list(board.attackers(not side,board.king(side)))
                assert attackers
                final = dict(move=move.uci(),attackers=attackers,alternatives=escape_count,
                             allAttackersHidden=all(view[square]=="?" for square in attackers),plyFromIntervention=i)
                board.pop()
        turn_index = int(not board.turn)
        assert 0 <= event["elapsed"] < clocks[turn_index]
        clocks[turn_index] += 2.-event["elapsed"]
        assert clocks == event["clocks"]
        board.push(move)
        reps[position_key(board)] += 1
    game_result,reason = outcome(board,reps)
    assert (game_result,reason) == (result["result"],result["reason"])
    score = .5 if game_result == "1/2-1/2" else float((game_result=="1-0")==side)
    if score==0 and reason=="King capturable":
        assert final is not None
    return dict(job=job["index"],case=job["parent"],defender=job["opponent"],repeat=job["repeat"],action=job["action"],
                points=score,plies=len(events),reason=reason,exposedStudentMoves=threatened,
                firstExposedSuffixPly=first,losingMove=final,receipt=result["receipt"])


def review():
    root = ROOT/"results"/NAME
    path = ROOT/"benchmarks/plans"/(NAME+".json")
    plan = read(path)
    assert read(root/"protocol.json") == plan
    claim = read(root/"review.json")
    rows = [replay(plan,root,j) for j in plan["jobs"]]
    assert claim["complete"] == len(rows)
    # Matched branches must restore the same private histories and student plan.
    matches = {}
    for r in rows:
        key = r["case"],r["repeat"],r["defender"]
        value = r.pop("receipt")
        histories = {s:v["history"] for s,v in value.items()}
        side = plan["cases"][str(r["case"])]["side"]
        assert matches.setdefault(key,(histories,value[side])) == (histories,value[side])
    summaries = {}
    case_gains = defaultdict(dict)
    paired_outcomes = {}
    for defender in plan["opponents"]:
        for a,name in enumerate(("student","correction")):
            subset = [r for r in rows if r["defender"]==defender and r["action"]==a]
            assert len(subset)==claim["opponents"][defender]["maxPoints"]
            assert sum(r["points"] for r in subset)==claim["opponents"][defender][name]
            final = [r["losingMove"] for r in subset if r["losingMove"] is not None]
            summaries[defender+"-"+name] = dict(WDL=dict(Counter(str(r["points"]) for r in subset)),
                      medianPlies=statistics.median(r["plies"] for r in subset),
                      kingExposedOnAssignedMove=sum(r["firstExposedSuffixPly"]==0 for r in subset),
                      kingCapturableLosses=len(final),allFinalAttackersHidden=sum(f["allAttackersHidden"] for f in final),
                      finalMoveHadEscape=sum(f["alternatives"]>0 for f in final))
        by_repeat = defaultdict(dict)
        for r in rows:
            if r["defender"] == defender:
                by_repeat[r["case"],r["repeat"]][r["action"]] = r["points"]
        assert len(by_repeat) == plan["repeats"]*len(plan["cases"])
        pairs = Counter((v[0],v[1]) for v in by_repeat.values())
        paired_outcomes[defender] = {f"{a:g},{b:g}":n for (a,b),n in sorted(pairs.items())}
        for c in plan["cases"].values():
            group = [r for r in rows if r["defender"]==defender and r["case"]==c["index"]]
            totals = [sum(r["points"] for r in group if r["action"]==a) for a in (0,1)]
            case_gains[c["id"]][defender] = totals[1]-totals[0]
    agreement = Counter(tuple((n>0)-(n<0) for n in (g["release"],g["misty-resolve"])) for g in case_gains.values())
    out = ROOT/"results/local-student-correction-followthrough-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    save(out/"branches.json",rows)
    result = dict(branches=len(rows),decisionEffectAgainstBothDefenders={str(k):v for k,v in agreement.items()},
                  panels=summaries,pairedStudentThenTeacherScores=paired_outcomes,casePointGains=case_gains,sourceScore=sha(root/"review.json"),
                  plan=sha(path),script=sha(Path(__file__).resolve()))
    save(out/"review.json",result)
    print(json.dumps(summaries))


if __name__=="__main__":
    with compute_slot("review complete student follow-through continuations"):review()
