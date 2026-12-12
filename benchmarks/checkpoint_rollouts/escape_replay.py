"""Score one frozen private decision rule on already played matched continuations."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.escape_policy import alternative, compare, group_score
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

BASE = ROOT/"benchmarks/plans/sketch5-survival-continuations-2026-11-14-v1.json"
OUT = ROOT/"results/local-king-escape-2026-11-14-rc1"


def main():
    # Opposite escapes in indistinguishable worlds cannot both receive credit.
    assert group_score([("view", [1,0]), ("view", [0,1])]) == .5
    assert group_score([("view", [1,0]), ("different", [0,1])]) == 1
    plan = read(BASE)
    origins = read(ROOT/"results/local-survival-archive-expansion-2026-11-14-v1/parents.json")
    choices = []
    for case in plan["cases"].values():
        source = origins[case["index"]]
        assert source["game"] == case["originGame"] and source["ply"] == case["ply"]
        archive = ("sketch5-recovery-confirmation-2026-11-13-v1" if source["opponent"]=="streaming-recovery"
                   else "sketch5-private-openings-2026-11-14-v1")
        paths = (ROOT/"results"/archive/source["game"]/"game")
        trace, = [p for p in paths.glob("*.jsonl") if sha(p)==source["traceSha"]]
        row, = [r for r in map(json.loads,trace.read_text().splitlines()) if r["ply"]==case["ply"]]
        assert row["move"]==case["actions"][0]
        view = source["privateHistory"]["observations"][-1]
        # The official legal menu is action-visible. Get it from a matching private search root.
        menu = set()
        for fen in row["roots"]:
            b=FowBoard(fen)
            if b.turn==(case["side"]=="white") and observation(b,b.turn)==view:
                menu={m.uci() for m in fow_moves(b)}
                break
        note=compare(row,view,menu,case["side"]=="white",source["seed"],float("inf"))
        choices.append(dict(parent=case["index"], trace=source["traceSha"], ply=row["ply"],
                            note=note, actions=case["actions"], matchingOption=alternative(row)==case["actions"][1]))
    save(OUT/"choices.json",choices)
    outcomes={}
    for job in plan["jobs"]:
        result=read(ROOT/plan["output"]/f"branch-{job['index']:04d}"/"result.json")
        assert result["job"]==job and result["status"]=="complete"
        case=plan["cases"][str(job["parent"])]
        won = result["result"]==("1-0" if case["side"]=="white" else "0-1")
        draw = result["result"]=="1/2-1/2"
        outcomes[job["parent"],job["opponent"],job["repeat"],job["action"]] = (
            1 if won else .5 if draw else 0, *(int(won or draw or result["plies"]>2*k) for k in (3,5,10)))
    summary={}
    switched=[c for c in choices if c["note"] and c["note"]["recommended"]]
    unresolved=[c["parent"] for c in switched if not c["matchingOption"]]
    for op in ("release","misty-resolve"):
        sums=[[0]*4 for _ in range(2)]
        count=0
        for c in choices:
            if c["parent"] in unresolved:
                continue
            select=int(bool(c["note"] and c["note"]["recommended"]))
            for repeat in range(2):
                for arm,a in enumerate([0,select]):
                    for i,x in enumerate(outcomes[c["parent"],op,repeat,a]):
                        sums[arm][i]+=x
                count+=1
        summary[op]=dict(pairs=count,original=sums[0],candidate=sums[1])
    report=dict(parents=len(choices), qualifying=sum(bool(c["note"]) for c in choices), switches=len(switched),
                unmeasurable=unresolved, columns=["terminalPoints","avoidedLossThrough3Replies","avoidedLossThrough5Replies",
                "avoidedLossThrough10Replies"], results=summary, choiceSha256=sha(OUT/"choices.json"),
                branchPlanSha256=sha(BASE), scope="Eight-root fixed work. Unknown counterfactuals excluded from both arms.")
    save(OUT/"report.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("king escape retrospective matched continuations"):
        main()
