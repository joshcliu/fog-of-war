"""Prepare referee-only prefixes and per-actor private streams for a bounded branch study."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.correction_returns.branch import position
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

BASE="benchmarks/plans/sketch5-private-correction-returns-2026-11-14-v1.json"
PARENTS="results/local-survival-archive-expansion-2026-11-14-v1/parents.json"
ID="sketch5-survival-continuations-2026-11-14-v1"


def main():
    previous=read(ROOT/BASE)
    checksum=read(ROOT/"results/local-survival-first-step-2026-11-14-v1/result.json")["parentsSha"]
    assert sha(ROOT/PARENTS)==checksum
    discovery="results/local-survival-prefixes-2026-11-14-v1"
    out=ROOT/discovery
    out.mkdir(exist_ok=False)
    hashes=dict(previous["hashes"])
    for name in (BASE,PARENTS,"benchmarks/correction_returns/survival_register.py",
                 "benchmarks/correction_returns/survival_study.py","scripts/remote_survival_returns.py",
                 "scripts/learning/survival_returns_worker.py","benchmarks/plans/local-survival-archive-expansion-2026-11-14-v1.json"):
        hashes[name]=sha(ROOT/name)
    cases={}
    jobs=[]
    for i,r in enumerate(read(ROOT/PARENTS)):
        source="sketch5-recovery-confirmation-2026-11-13-v1" if r["opponent"]=="streaming-recovery" else "sketch5-private-openings-2026-11-14-v1"
        replay_path=ROOT/"results"/source/r["game"]/"game/replay.json"
        replay=read(replay_path)
        frames=replay["frames"][:r["ply"]+2]
        d=out/f"parent-{i:03d}"
        d.mkdir()
        prefix=[]
        elapsed=[]
        for ply,(a,b) in enumerate(zip(frames,frames[1:])):
            seat=ply%2
            spent=a["clocks"][seat]+2.-b["clocks"][seat]
            assert 0<=spent<a["clocks"][seat]
            elapsed.append(spent)
            prefix.append(dict(move=b["move"],elapsed=spent))
        save(d/"prefix.json",prefix[:-1])
        for side in ("white","black"):
            private=dict(side=side,observations=[f[side] for f in frames[:-1]],
                         ownMoves={str(k):e["move"] for k,e in enumerate(prefix[:-1]) if (k%2==0)==(side=="white")})
            if side==r["side"]:
                assert private==r["privateHistory"]
            private["clock"]=frames[-2]["clocks"][int(side=="black")]
            save(d/(side+"-private.json"),private)
        case=dict(index=i,id=d.name,side=r["side"],ply=r["ply"],actions=[r["original"],r["alternative"]],
                  rootSeconds=elapsed[-1],originGame=r["game"],originSeed=r["seed"],originOpponent=r["opponent"],replaySha=sha(replay_path))
        position(dict(discovery=discovery),case)
        cases[str(i)]=case
        for p in d.iterdir():
            hashes[str(p.relative_to(ROOT))]=sha(p)
        for repeat in range(2):
            seed=2112001000+4*i+2*repeat
            for opponent in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=i,seed=seed,repeat=repeat,opponent=opponent,action=action))
    random.Random(2112005000).shuffle(jobs)
    for i,j in enumerate(jobs):
        j["index"]=i
    assert len(cases)==53 and len(jobs)==424
    p={k:previous[k] for k in ("rosterPlan","payload","python","nativePython","resources","gpus","maxSuffixPlies","wallSeconds","branchWallSeconds","resourceProfile")}
    p.update(id=ID,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),discovery=discovery,
             output="results/"+ID,runner="benchmarks/correction_returns/survival_study.py",cases=cases,jobs=jobs,
             hashes=hashes,remoteHashes=previous["remoteHashes"],parentsSha=checksum,
             hypothesis="Switching once to the native solver's highest-valued strictly safer alternative at the first eligible risky decision increases terminal points against two independent search opponents. No fitted classifier, repeated interventions, or new engine has been qualified.",
             endpoints="106 paired comparisons per opponent; average points across 53 parents and two fresh repeats, paired colors clustered by original opponent+seed. Both opponents require strictly positive conservative terminal-point gain and lower two-sided paired family bootstrap bound above zero (5000 resamples). Censoring contributes its worst plausible gain. No early selection, retries or strength advance from this retrospective distribution alone. After any pass, collect fresh independent whole-game families and test native auxiliary as well as release. A failure stops this selector.",
             controls="Both continuations restore their own original private observations/own actions before any move. No opponent identity, true board or future actions given to a decision maker. Frozen release continues the acting side, frozen release or original Misty Resolve continues the opposing side. Actors are cold-restored, not a claim about the original live process's hidden RNG. Charge the same original decision wall seconds to both forced initial moves. Keep original clocks, two fresh repeat seeds per parent, balanced common random numbers. Host allocations, source pins, verified parity and errors use the existing completed Linux runner.")
    save(ROOT/"benchmarks/plans"/(ID+".json"),p)
    print(ID,len(jobs),len(hashes))


if __name__=="__main__":
    with compute_slot("freeze private prefixes and qualify referee/clock restoration"):
        main()
