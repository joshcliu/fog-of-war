"""Seal the two selectors, both run seeds, and every eligible parent before terminal play."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import random
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import read,save,sha
from benchmarks.correction_returns.branch import position


def main():
    source="benchmarks/plans/sketch5-private-search-corrections-2026-11-14-v1.json"
    discovery=read(ROOT/source)
    directory=ROOT/discovery["output"]
    config=dict(discovery=discovery["output"])
    cases={}
    jobs=[]
    nodes=[[],[]]
    seconds=[[],[]]
    matrix=Counter()
    remote=dict(discovery["remoteHashes"])
    def freeze(path):
        remote[str(path.relative_to(ROOT))]=sha(path)
    for name in ("rows.json","protocol.json","stage.json","pins.json","hardware.json"):
        freeze(directory/name)
    parent_rows=read(directory/"rows.json")
    assert len(parent_rows)==48 and read(directory/"stage.json")["admitTerminalComparisons"]
    for row in parent_rows:
        c=discovery["cases"][row["index"]]
        folder=directory/c["id"]
        freeze(folder/"result.json")
        assert c["split"]=="discovery" and read(folder/"result.json")==row
        if row["status"]!="eligible": continue
        for name in ("opening.json","white-private.json","black-private.json","prefix.json","control.json","teacher.json"):
            freeze(folder/name)
        first=read(folder/"opening.json")
        private=folder/(c["side"]+"-private.json")
        actions=[first["original"],first["alternative"]]
        chosen=[False,False]
        pair=[read(folder/(k+".json")) for k in ("control","teacher")]
        assert all(t["transcriptSha256"]==sha(private) and t["seed"]==c["solveSeed"] for t in pair)
        if row.get("reason")=="complete paired values":
            assert pair[0]["roots"]==pair[1]["roots"] and pair[0]["digest"]==pair[1]["digest"]
            for i,t in enumerate(pair):
                chosen[i]=t["values"][actions[1]]>t["values"][actions[0]]
                seconds[i].append(t["seconds"])
                nodes[i].append(t["nodes"])
            assert chosen==[row["controlChanged"],row["changed"]]
            matrix[tuple(chosen)]+=1
        c=dict(c,actions=actions,rootSeconds=first["rootSeconds"],teacher=chosen[1],control=chosen[0])
        position(config,c)
        cases[str(c["index"])]=c
        for rep,seed in enumerate(c["branchSeeds"]):
            for opponent in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=c["index"],seed=seed,repeat=rep,opponent=opponent,action=action))
    assert sum(c["teacher"] for c in cases.values())>=8
    random.Random(2111560000).shuffle(jobs)
    for i,j in enumerate(jobs): j["index"]=i
    uid="sketch5-private-correction-returns-2026-11-14-v1"
    sources=list(sorted(str(p.relative_to(ROOT)) for p in Path(__file__).parent.glob("*.py")))
    sources.extend([source,"benchmarks/continuation_value/actor_v3.py","benchmarks/continuation_value/worker_v3.py",
                    "benchmarks/calibrate_parallel.py","benchmarks/run_depth_eval.py",
                    "scripts/remote_correction_returns.py","scripts/learning/correction_returns_worker.py"])
    plan=dict(id=uid,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
              **config,output="results/"+uid,runner="benchmarks/correction_returns/study.py",
              rosterPlan=discovery["rosterPlan"],payload=discovery["payload"],python=discovery["python"],
              nativePython=discovery["nativePython"],gpus=[],resourceProfile="learning-rss-v1",resources=dict(maximumWorkers=32),
              maxSuffixPlies=384,wallSeconds=14400,branchWallSeconds=950,cases=cases,jobs=jobs,
              hashes={**discovery["hashes"],**{s:sha(ROOT/s) for s in sources}},remoteHashes=remote,
              sourceStudyAudit=dict(paired=len(seconds[0]),choiceCounts={f"control={a},teacher={b}":n for (a,b),n in matrix.items()},
                    actualMedianSeconds=list(map(statistics.median,seconds)),medianNodes=list(map(statistics.median,nodes))),
              analysis="Each eligible parent and both actions face both historical opponents on four matched repeats at the original clocks. Repeats 2/3 decide gain. Missing comparisons keep the original. Shortcuts and replacements prohibited. Bootstrap and qualification for a potential student occur on fresh validation/test only after discovery passes. Count hard failures separately and stop. A suffix hitting the cap produces a conservative gain interval. Allow empty restored beliefs to play the base recovery/fallback policy. Audit cold restore equality between arms. Measure the equal-budget selector on exactly the same outcomes. A gain shared by the equal-budget selector cannot be attributed to more compute.")
    save(ROOT/"benchmarks/plans"/(uid+".json"),plan)
    print(uid,len(jobs),"branches",plan["sourceStudyAudit"])


if __name__=="__main__":
    main()
