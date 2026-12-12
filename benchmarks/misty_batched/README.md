# Batched bounded Misty A3

Opt-in experiment built independently from verified upstream and V2 scaffolding.
The new cursor processes up to 32 successors from one selected parent, generating
its move list once. It checks the deadline between moves and saves the first
unexamined offset before returning. Every eighth quantum serves the oldest
retained continuation; the other seven favor the furthest history endpoint.
One pending slot is reserved for the active parent, so pending work stays within
262,144 even while children are generated. Current outputs retain their separate
262,144 cap. This changes pruning order at a full queue; it is not exact inference.

Time, root count, evaluator, solve/commit behavior and all other bounds stay as in
V2. `--bounded` is required. This does not change the default bot.

Protocol: `../plans/sketch5-misty-batched-2026-11-01-v3.json`.
Runner: `../run_misty_batched_study.py --plan <protocol>`.
Job: `sketch5-misty-batched-v3`; build: `.build/misty-batched-v3`;
output: `results/sketch5-misty-batched-2026-11-01-v3`.
Never duplicate an existing job or reuse its output/seeds. All candidate execution
is on Sketch5 under the registered source/compute locks and resource limits.

Frozen V2 is the fresh-seed diagnostic comparator. Original development, prior
validation and six new historical validation streams have separate 95% coverage
gates. Batching must reduce combined misses in the two known problem histories
and avoid an aggregate regression. Exact support, one-step interruption, queue
integrity/fairness, memory, deadlines, default-off and solver parity, plus 32
startups precede safety games. The runner then conditionally advances through
8 safety, 24 screen, and 100 confirmation games; no automatic default promotion.
