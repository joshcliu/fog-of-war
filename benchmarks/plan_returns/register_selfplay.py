"""Register an independent full-game policy-learning experiment before sampling any rewards."""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    job="terminal-plan-selfplay-2026-11-16-v1"
    held=ROOT/"benchmarks/plans/sketch5-plan-execution-returns-2026-11-16-v1.json"
    previous=read(held)
    reserved={tuple(c["opening"]) for c in previous["cases"].values()}
    corpus=ROOT/"results/sketch5-private-teacher-2026-11-14-v2"
    groups=defaultdict(list)
    for result in sorted(corpus.glob("game-*/result.json")):
        split=read(result)["spec"]["split"]
        replay=result.parent/"referee.json"
        opening=tuple(read(replay)["moves"][:8])
        groups[opening].append((replay,split))
    candidates=[g[0][0] for k,g in groups.items() if k not in reserved and len(k)==8 and {s for _,s in g}=={"train"}]
    chooser=random.Random(17007501)
    chooser.shuffle(candidates)
    origins={}
    for replay in candidates:
        data=read(replay)
        length=min((12,24,36)[len(origins)%3],len(data["moves"])-1)
        if length<8:
            continue
        frames=data["frames"]
        prefix=[[m,frames[i]["clocks"][i%2]+2-frames[i+1]["clocks"][i%2]] for i,m in enumerate(data["moves"][:length])]
        origins[replay.parent.name]=dict(prefix=prefix,source=str(replay.relative_to(ROOT)),sha256=sha(replay))
        if len(origins)==96:break
    assert len(origins)==96
    encoder=previous["encoder"]
    initial=previous["experts"]
    returns="results/local-private-action-returns-2026-11-16-v1/returns.json"
    files=[encoder,initial,returns,str(held.relative_to(ROOT)),"research/four_turn_private_policy.py","research/private_attack_map.py",
           "research/private_action_returns.py","research/full_menu_player.py","research/terminal_plan_player.py",
           "vendor/mit-starter/referee.py","vendor/mit-starter/uniform_random.py","benchmarks/compute_slot.py",
           "benchmarks/submission_composition/study.py","benchmarks/plan_returns/terminal_player.py",
           "benchmarks/plan_returns/terminal_selfplay.py",str(Path(__file__).resolve().relative_to(ROOT))]
    plan=dict(id=job,output="results/local-"+job,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
              initial=initial,encoder=encoder,returns=returns,origins=origins,seeds=[170075311,170075443],rounds=6,
              groupsPerRound=48,batchGroups=8,lr=.0015,defenders=["imitation","factored"],pairs=64,evalSeed=170081000,
              question="Does training the full private move-generation and plan distribution directly on on-policy terminal outcomes improve whole games across defenders? Compare both new training seeds to the identical initialized inference architecture.",
              sample="Use only previously unselected train-only eight-ply families from the 512-game corpus. Exclude all 120 current Sketch5 origins, test and validation openings. No website downloads. Randomize separately by seed. Three quarters of training pairs restore a real 8-36 ply prefix and both players' own private observations; one quarter start normally. Evaluation uses fresh complete games from move one with 64 color-swapped seed pairs per defender, shared across models.",
              training="Six rounds per seed, 48 independent pairs per round, eight pairs per optimizer step. Within each pair actor, side, true starting position and defender are fixed while both trajectories sample independently. Apply half the difference in returns times difference in joint score gradients. Sample a private option every four own moves and a legal move every own turn. Train option prior, move scores and hidden layers; freeze only the private encoder and prior embeddings. Fixed independent baseline in each pair, exact terminal game points, no intermediate or privileged reward. Adam ascent with global norm clip 1. Frozen imitation, start-of-round self, and greedy embedding prior each supply a third of training defenders. Both candidate and imitation exclude certainly exposed moves whenever their own private rays show an alternative. All eight experts and every other legal move remain available. No learned model sees a full board, terminal outcome history or opponent observation at decision time.",
              resources="Independent local experiment under its own compute lease while the frozen Sketch5 study runs. Two CPU worker processes for training, at most four for evaluation, single-threaded BLAS. No change to Linux manifests. In-process simulation charges move calculation against 180+2, checks every legal list versus referee and plays to terminal. Serialize all moves, seeds and charges. Repeat a full validation game through the actual MIT protocol, check move-for-move parity. This tests move policy and does not benchmark native arena CPU speed.",
              gate="Both training seeds must at least tie imitation against each defender, with mean matched gain >=5 percentage points on each defender and overall stratified color-pair bootstrap 95% lower bound >0. Candidate for a separate native-opponent test only. Aggregate using both seeds without selecting the better. Fixed seed one follows up on a pass. Count failures, stop for any bad legality, nonfinite model, clock or replay mismatch, unexpected horizon of 800, failed exit or failed integrity check. No training restart or seed reroll.")
    plan["hashes"]={name:sha(ROOT/name) for name in files}
    plan["hashes"].update({case["source"]:case["sha256"] for case in origins.values()})
    save(ROOT/"benchmarks/plans"/(job+".json"),plan)
    print(job,len(origins))


if __name__=="__main__":
    with compute_slot("register terminal-reward policy training"):
        main()
