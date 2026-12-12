"""Seal a fresh paired panel using the completed reveal study's exact Linux binary."""
import hashlib
import json
from pathlib import Path
from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_reveal_fixture.register import JOB as PREVIOUS, PLANS, ROOT

HERE = Path(__file__).resolve().parent
JOB = "sketch5-v8-shared-opponent-replies-2026-11-27-v1"


def register():
    parent = PLANS / (PREVIOUS+".json")
    p = json.loads(parent.read_bytes())
    p.pop("amendment")
    brain = p["output"]+"/brain"
    p["remoteHashes"][brain] = hashlib.sha256((ROOT/brain).read_bytes()).hexdigest()
    for f in (parent, HERE/"study.py", HERE/"coupled.py", HERE/"register.py"):
        p["hashes"][str(f.relative_to(ROOT))] = hashlib.sha256(f.read_bytes()).hexdigest()
    prefixes = list(dict.fromkeys(tuple(v) for seed in (2312871901, 2312871907)
                                 for v in fresh_openings(seed)))
    assert len(prefixes) >= 16
    origins = [dict(block=b, side=s, turn=4+(b//2)%4, seed=2310016121+b*4096,
                    opening=list(prefixes[b//2]) if b%2 else [],
                    placebo=(b//2+b%2)%2==0) for b in range(32) for s in (0,1)]
    p.update(id=JOB, runner="benchmarks/v8_shared_replies/study.py", output="results/"+JOB, queuedAfter=PREVIOUS,
             researchBrain=brain, origins=origins, bootstrapSeed=2312871931,
             qualificationSeed=p["qualificationSeed"],
             clocks="Grant remains off-clock with 128 completed move menus and 64 complete solver updates in both arms. Both independent focal actors receive identical banks while their moves agree; each synchronized turn debits both the larger real focal decision cost, including the turn on which they split. An actual time/worker forfeit is recorded. A single shared v7 actor consumes exactly one ordinary clock charge per common turn. Each split continuation uses its own ordinary 180+2 clock afterwards.",
             coupling="New harness only; prior Linux research binary hash pinned. Share the already locked original move and first v7 reply as before. Compare moves by separate focal workers in randomized order. If equal, verify both referee positions, bank and v7 private histories match, ask a single live v7 actor, mirror its reply and debit. At the first different focal move clone v7's current private workers and supervisor, then continue both to terminal. Never share actions beyond the split or relay either branch's hidden state to decision-makers. Audit the earliest differing ply in both saved games, all common v7 moves and bank deltas, split actions, and terminal outcomes. Stop admissions on a split snapshot integrity failure.",
             placebo="On 32 prespecified origins, balanced by color and prefix type, also compare identical copies of the early actor for up to three subsequent own decisions. Same clocks, randomness and shared-reply mechanism. Report how often identical searches split and how often treatment arms split within the same horizon on those same origins. These short controls measure timing noise and have no strength score.",
             primary="On 64 scheduled fresh origins, report after minus before points, both colors, saved/cost games, neutral deltas on pre-enrollment exclusions, all forfeits and a 10000-draw stratified opening-block 95% bootstrap interval (32 paired-color blocks; 16 natural, 16 fresh quiet opening prefixes). Retain all 128 potential continuations including same-line outcomes. Gate for a separate charged-clock test: >=48 enrolled, no forfeits in field or drift control, all integrity checks pass, paired interval lower bound >0. No automatic promotion. The primary estimate is a comparison of whole continuations under the shared-reply rule; first-changed-move and identical-policy diagnostics localize effects but do not identify a move's fixed-tail causal value.")
    with (PLANS/(JOB+".json")).open("x") as f:
        json.dump(p, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    register()

