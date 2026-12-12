"""Register the intervention before launching any strength continuations."""
import hashlib
import json
from pathlib import Path


HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/"benchmarks/plans"
JOB="sketch5-v8-before-commit-forks-2026-11-26-v2"
PREVIOUS="sketch5-v8-uncapped-opening-eight-2026-11-26-v1"
EXCHANGE="sketch5-v8-exchange-plan-2026-11-25-v1"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def register():
    census,lab=[json.loads((PLANS/(name+".json")).read_text()) for name in (PREVIOUS,EXCHANGE)]
    plan={k:lab[k] for k in ("clock","frozenExperiment","opponent","stockfish","modelPython","release","example","baseLaboratory")}
    pins,server={},{}
    for parent in (census,lab):
        for group,all_pins in (("hashes",pins),("remoteHashes",server)):
            for name,h in parent[group].items():
                assert name not in all_pins or all_pins[name]==h
                all_pins[name]=h
    for path in [*HERE.glob("*.py"),HERE/"plans.hpp",*(PLANS/(n+".json") for n in (PREVIOUS,EXCHANGE))]:
        pins[str(path.relative_to(ROOT))]=digest(path)
    base=Path(plan["baseLaboratory"])
    server[str(base/"brain")]=digest(ROOT/base/"brain")
    superseded=PLANS/(JOB[:-1]+"1.json")
    origins=json.loads(superseded.read_bytes())["origins"]
    pins[str(superseded.relative_to(ROOT))]=digest(superseded)
    plan.update(id=JOB,runner="benchmarks/v8_before_commit/study.py",output="results/"+JOB,
        censusSources=census["censusSources"],qualificationSeed=963720007,bootstrapSeed=963720019,
        amendment="Prelaunch clock-receipt assertion uses the referee frame precision. Identical origins, criteria and policies; no earlier games.",
        origins=origins,hashes=pins,remoteHashes=server,seconds=.60,
        resources=dict(maximumWorkers=16,placementSampleSeconds=1,reserveGiB=64,rssGateGiB=24),
        question="Does comparing two opening plans before commitment improve next-move choice, and do the gains survive the loss of ordinary carried preparation?",
        baseline="Uncapped eight-own-move census from the previous study, same faster v7 belief and ordinary 256-root carry thereafter. Rival is a fork-capable, fixed-work parity checked twin of submitted v7. At one prespecified decision, pause both arms after the common solver and before reply preparation. No cap added to opening construction.",
        policy="The control locks the provisional move. The candidate compares it with the highest-utility other move from the live root. Up to 32 weighted root draws with replacement using solver reach times chance. On each draw both moves get the same root and reply quantile, with alternating evaluation order. Simulated opponents use their own modeled history policy, 90% solver and 10% uniform, or uniform for unseen histories. Group every next decision by both of our new private views after the specified move, score every legal follow-up with native fog terminal and Stockfish leaves and require a single action per group. A partial draw is discarded. Need >=8 complete paired draws and >=.02 signed value lead to switch. Native after-choice prep uses remaining time.",
        experiment="64 origins, 32 paired seed blocks with both candidate colors against submitted v7. Half natural, half unused four-ply prefixes. Predesignate one own move 3 through 8 per origin. Require search, >=12s, and quiescent seats. Record all misses, prefix failures and forfeits. At each eligible origin copy the full private actors before either probe and give .60s each. Debit both the greater of .60 and the measured two elapsed costs. Fork both resulting policies even on agreement. On disagreement add a third continuation forcing the new move on the control's post-preparation state. Randomized evaluation order and matched future seat streams. Full game clocks 180+2. Report all preparation overruns. No referee state enters move choice.",
        inference="Report policy delta and move-only delta per scheduled origin (unavailable origins contribute zero intervention); conditional loss-to-win, win-to-loss and draw transitions; paired bootstrap at opening/seed block. At least 32 eligible, 12 changes, positive lower 95% bounds on both deltas, and zero forfeits permit a fresh head-to-head test only. No rerolls or interim selection.",
        preflight="Linux THP off, pinned inputs; default-off fixed-work release parity on focal and opponent actors; identical-action fork with equal choices; actual before and after commands exercised on an archived private position before new origins.")
    with (PLANS/(JOB+".json")).open("x") as f:
        json.dump(plan,f,indent=2);f.write("\n")

if __name__=="__main__":register()
