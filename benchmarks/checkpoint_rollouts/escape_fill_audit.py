"""Verify additional hidden-action branches against the signed controls and complete the table."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import fow_moves,observation,outcome,position_key
from benchmarks.correction_returns.branch import position
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    p=read(ROOT/"benchmarks/plans/sketch5-king-escape-missing-branches-2026-11-14-v1.json")
    old=read(ROOT/p["baselinePlan"])
    out=ROOT/p["output"]
    assert read(out/"protocol.json")==p
    rows=read(out/"comparisons.json")
    summary=read(ROOT/"results/local-king-escape-2026-11-14-rc1/report.json")["results"]
    for r in rows:
        j=r["job"]
        assert j==p["jobs"][j["index"]]
        c=p["cases"][str(j["parent"])]
        folder=out/f"branch-{j['index']:04d}"
        finish=read(folder/"result.json")
        original=ROOT/old["output"]/f"branch-{r['control']:04d}"/"result.json"
        assert sha(original)==r["controlSha"] and read(original)["receipt"]==finish["receipt"]
        b,reps,clocks,priv=position(p,c)
        events=[json.loads(x) for x in (folder/"moves.jsonl").read_text().splitlines()]
        assert events[0]["move"]==c["actions"][1] and events[0]["elapsed"]==c["rootSeconds"]
        for e in events:
            assert outcome(b,reps) is None and e["move"] in {m.uci() for m in fow_moves(b)}
            seat=int(not b.turn)
            assert 0<=e["elapsed"]<clocks[seat]
            clocks[seat]+=2.-e["elapsed"]
            assert all(abs(v-w)<1e-7 for v,w in zip(clocks,e["clocks"],strict=True))
            b.push_uci(e["move"])
            reps[position_key(b)]+=1
        assert outcome(b,reps)==(finish["result"],finish["reason"]) and len(events)==finish["plies"]
        result=summary[j["opponent"]]
        result["pairs"]+=1
        for key,metrics in (("original",r["original"]),("candidate",r["alternative"])):
            result[key]=[a+b for a,b in zip(result[key],metrics,strict=True)]
    assert all(v["pairs"]==106 for v in summary.values())
    save(ROOT/"results/king-escape-rc1-complete-continuations.json",dict(rows=rows,results=summary,verifiedNewBranches=len(rows),
         parents=53, repeats=2, columns=["terminalPoints","avoidedLossThrough3Replies","avoidedLossThrough5Replies","avoidedLossThrough10Replies"]))
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("complete king escape paired-continuation audit"):
        main()
