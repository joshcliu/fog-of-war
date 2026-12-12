"""Register the complete first iteration independently of tactical incidents or game results."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-private-policy-iteration-2026-11-15-v1"
TEMPLATE="benchmarks/plans/sketch5-student-outcomes-2026-11-14-v1.json"


def main():
    prior=read(ROOT/TEMPLATE)
    models=dict(start=prior["model"],
        historical="results/sketch5-selfplay-pilot-2026-11-10-v1/seed-75010001/final.pt",
        heldout="results/sketch5-selfplay-pilot-2026-11-10-v1/seed-75010002/final.pt")
    files=[TEMPLATE,"research/branch_iteration.py","benchmarks/branch_iteration/register.py",
           "benchmarks/branch_iteration/study.py","benchmarks/branch_iteration/contracts.py",
           "scripts/remote_branch_iteration.py","scripts/learning/branch_iteration_worker.py",
           "scripts/learning/process_tree.py","scripts/remote_worker.py","research/selfplay/bot.py",
           "research/selfplay/model.py","research/selfplay/private.py","research/selfplay/environment.py",
           "benchmarks/compute_slot.py","benchmarks/continuation_value/study_v3.py","benchmarks/submission_composition/study.py",
           "vendor/mit-starter/referee.py","vendor/mit-starter/uniform_random.py"]
    rng=random.Random(132100001)
    origins=[]
    for i in range(256):
        white=i%2==0
        # Choose a decision index before the roll-in. Keep every early terminal as a receipt.
        turn=rng.randrange(0,8) if i%8<2 else rng.randrange(8,24) if i%8<6 else rng.randrange(24,48)
        origins.append(dict(index=i,seed=132110000+i,white=white,ply=2*turn+int(not white),
            opponent="start" if i%4<2 else "historical",branches=[132200000+8*i+j for j in range(8)]))
    evals=[]
    for pair in range(64):
        for white in (True,False):
            for o,opponent in enumerate(("start","heldout")):
                for candidate in ("start","K1","K8"):
                    evals.append(dict(index=len(evals),pair=pair,seed=132300000+4*pair+2*o+int(not white),
                                      candidate=candidate,white=white,opponent=opponent))
    rng.shuffle(evals)
    for i,j in enumerate(evals):j["index"]=i
    plan=dict(id=ID,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
              resourceProfile="learning-rss-v1",resources={"maximumWorkers":24},gpus=[],wallSeconds=14400,
              python=prior["python"],runner="benchmarks/branch_iteration/study.py",output="results/"+ID,models=models,
              repeatsCompared=[1,8],fitSeed=132400001,learningRate=.00003,batch=8,epochs=4,maxPlies=1536,
              minDistinct=32,origins=origins,evaluations=evals,
              hashes={k:sha(ROOT/k) for k in files if not k.startswith("vendor/")},
              remoteHashes={k:sha(ROOT/k) for k in [*models.values(),*(f for f in files if f.startswith("vendor/"))]},
              method="Train the complete recurrent private policy on entire private histories. Initialize both from the same search-distilled student. At ordinary prespecified decisions in fresh full-game roll-ins against the frozen student or an earlier RL checkpoint, branch every legal action through eight matched, independent terminal continuations. Only the simulator knows the physical board. Both actors receive genuine separate private observations. The target for legal action a is pi(a) times [1 + 0.4 times (Q(a) minus the pi-weighted mean Q)]. It sums to one, stays positive for positive priors and commutes with averaging over indistinguishable hidden states. K1 uses the first repeat; K8 uses all eight. Frozen architecture, priors, optimizer, epochs and data families. Train from one row per distinct private history. Preserve early terminal roll-ins; any censored/error game stops the study. Exact referee replay of all sibling trajectories. Limits here are compute controls, not move adjudication.",
              evaluation="Three policies times two fixed opponents times 64 fresh color pairs (768 whole games). The second opponent is an unseen checkpoint from the same historical training family. Estimate K8-minus-K1 and K8-minus-warm by paired-seed bootstrap separately for each opponent. Advance if K8's lower paired 95% bound exceeds zero versus warm and mean delta versus K1 is nonnegative against both. A compute-scaling claim additionally requires positive lower bounds versus K1 against both. Screen the qualifying frozen weights at arena clock from the starting position against full Misty-based Fogitos and two historical search opponents, followed by independent replication. Training is offline on physical positions sampled by roll-ins; runtime takes only own observations and legal actions. No live search in this first checkpoint.")
    save(ROOT/"benchmarks/plans"/(ID+".json"),plan)


if __name__=="__main__":main()
