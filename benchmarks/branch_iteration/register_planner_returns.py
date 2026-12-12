"""Freeze the real games, two private histories and already sealed planner decisions."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha


def main():
    prior=read(ROOT/"benchmarks/plans/sketch5-emergency-clock-returns-2026-11-15-v1.json")
    diagnostic=ROOT/"results/local-observation-planner-2026-11-15-v1"
    audit=ROOT/"results/local-observation-planner-audit-2026-11-15-v1/audit.json"
    assert read(audit)["earnedTerminalTest"] and read(diagnostic/"result.json")["qualifiedForTerminalGames"]
    job="sketch5-observation-planner-returns-2026-11-15-v1"
    discovery="results/local-observation-planner-origins-2026-11-15-v1"
    base=ROOT/discovery;base.mkdir(exist_ok=False)
    p={k:prior[k] for k in ("python","payload","nativePython","resources","rosterPlan","resourceProfile","branchWallSeconds","wallSeconds","gpus")}
    p.update(id=job,output="results/"+job,runner="benchmarks/branch_iteration/planner_returns.py",discovery=discovery,
             status="registered",opponents=["release","misty-resolve"],repeats=2,maxSuffixPlies=800,
             registeredAt=datetime.now(timezone.utc).isoformat(),
             design="Every eligible game from the registered two-panel stockfish private-plan diagnostic. Freeze native, single-world and diverse first moves, play each distinct first move once per common opponent/seed repeat and share its outcome when two arms chose it. Both bots restored from their full private prefixes. Equalize the first-move charge at the recorded native wall time; future turns use actual 180+2 clocks. This isolates decision quality. The native actors resume on the next turn; these suffixes do not estimate from-opening strength or deployable timing. Every censored branch, execution failure, or move/clock/identity mismatch stops the run. Require positive paired 95% lower score-rate gain versus both controls against both defending policies to qualify for live-budget integration. Bootstrap complete source-seed families, including all eligible seats of a seed together. No redistribution of future seeds or promotion.")
    remote={k:v for k,v in prior["remoteHashes"].items() if k.startswith(p["payload"]+"/") or "installation-manifest" in k}
    files=[p["rosterPlan"],p["runner"],"benchmarks/branch_iteration/register_planner_returns.py",
           "benchmarks/search_corrections/study.py","benchmarks/misty_issue_combination/parallel_remainder.py",
           "benchmarks/guard_monotonic_games/run.py","benchmarks/compute_slot.py","benchmarks/correction_returns/branch.py",
           "benchmarks/correction_returns/study.py","benchmarks/correction_returns/resolve_actor.py",
           "benchmarks/continuation_value/actor_v3.py","benchmarks/continuation_value/worker_v3.py","benchmarks/continuation_value/study_v3.py",
           "benchmarks/continual_search/startup_admission.py","benchmarks/misty_validation/contracts.py",
           "benchmarks/submission_composition/study.py","scripts/learning/process_tree.py","scripts/remote_worker.py",
           "scripts/remote_planner_returns.py","scripts/learning/planner_returns_worker.py",str(audit.relative_to(ROOT)),
           str((diagnostic/"result.json").relative_to(ROOT))]
    cases={};jobs=[]
    for r in read(diagnostic/"cases.json"):
        if r["status"]!="complete":continue
        s=r["spec"];i=len(cases);folder=base/s["id"];ply=s["ply"];color="white" if s["white"] else "black"
        played=ROOT/s["directory"]
        sealed=diagnostic/s["id"]/"private-plan.json"
        actions=read(sealed)["actions"]
        assert actions==r["actions"]
        files.append(str(sealed.relative_to(ROOT)))
        frames=read(played/"replay.json")["frames"]
        remote[str((played/"replay.json").relative_to(ROOT))]=sha(played/"replay.json")
        assert frames[ply+1]["move"]==actions["native"]
        def charge(j):return frames[j]["clocks"][j%2]+2-frames[j+1]["clocks"][j%2]
        prefix=[dict(move=frames[j+1]["move"],elapsed=charge(j)) for j in range(ply)]
        save(folder/"prefix.json",prefix)
        for k,seat in enumerate(("white","black")):
            save(folder/(seat+"-private.json"),dict(side=seat,observations=[f[seat] for f in frames[:ply+1]],
                ownMoves={str(j):prefix[j]["move"] for j in range(k,ply,2)},clock=frames[ply]["clocks"][k]))
        c=dict(index=i,id=s["id"],ply=ply,side=color,originSeed=s["seed"],cohort=s["panel"],
               policy=actions,actions=sorted(set(actions.values())),rootSeconds=charge(ply))
        position(p,c)
        cases[str(i)]=c
        for rep in range(p["repeats"]):
            for o,opp in enumerate(p["opponents"]):
                for a in range(len(c["actions"])):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opp,action=a,seed=133550100+16*i+4*rep+2*o))
    random.Random(133550077).shuffle(jobs)
    for i,j in enumerate(jobs):j["index"]=i
    files.extend(str(f.relative_to(ROOT)) for f in base.rglob("*.json"))
    p.update(jobs=jobs,cases=cases,hashes={f:sha(ROOT/f) for f in files},remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(job+".json"),p)
    print(job,len(cases),len(jobs))


if __name__=="__main__":
    with compute_slot("register terminal test for observation planner"):main()
