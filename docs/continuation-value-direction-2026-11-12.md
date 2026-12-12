# Private-history continuation values: next architecture direction

Status: design only. No new collection, model fitting or playing candidate has
been dispatched. Register exact inputs, commands, resources and seeds before
execution. The native sampling comparison is completed and failed its usefulness
gate; it is not a reason to promote or tune a solver on the same graphs.

## Architectural question

Can an information-state continuation value improve on the current use of
perfect-information Stockfish frontier scores? The intended eventual change is
to value decisions under what players know and how they can play, with a small
learned model amortizing expensive continuation search. This is not another
king-risk override, a larger board cap, or an unconstrained restart of RL training.

The discovery screen lost despite only one exhausted belief in 1,784 candidate
decisions. Some losses had all compatible worlds represented and already valued
the actual losing reply badly; the aggregate still preferred the gamble.
Conversely, some sacrifices won. Neither retrospective material loss nor avoiding
one immediate capture is sufficient to label an alternative decision superior.
Native finite-game solving now achieves small equilibrium gaps and dense/sample
top-one policies agree in all 32 comparisons. These facts motivate investigating
the modeled game and its continuation values; they do not establish a causal
diagnosis or validate a neural replacement.

## Bounded first implementation

Build a continuation harness that can start from a reached private history and
branch one action, then play out both sides with frozen policies. Begin with the
candidate's private decision at the first own turn at or after ply 24 in each
color of the first four ordinal pairs against Fogitos v5 in the completed
discovery cohort. These are openly declared development games; do not select
parents by losses, material swings, or favorable counterfactual results. A short
game yields no eligible parent and is recorded, not replaced ad hoc.

At each eligible parent, compare the recorded selected action with the
highest-valued other legal action in the sealed private action-value table.
Choose the alternatives before running continuations, and preserve the entire
table and history hash. Two fresh paired continuation seeds per action give at
most 32 continuations. These are plumbing/mechanism data, too few to train or
claim stronger play. Freeze exact choices and seeds in the execution protocol.

Use frozen v5 continuation policies for both players so branch comparisons share
the same future policy. Reconstruct each actor from only its own chronological
observations and own moves; the referee alone restores the real board, move
stack, repetition state and clocks. Historical reconstruction is measured but
off the resumed game clock and is not claimed to recreate the old live search
tree. Both branches use the same reconstruction procedure. A replay file or
opponent move coordinates must not be available to a decision process.

Before continuations, verify transcript reconstruction, private observation and
legal-action equality at the branch point, independent actor state, deterministic
fixed-work replay and terminal/repetition handling. The forced action must be
legal from that player's observation. Preserve timing, source/binary hashes,
resource allocation, all failures and any truncated outcomes. A fixed-work
engineering pilot can use the existing private engine interface; register its
exact iterations, 180+2 clock treatment and final cap rather than inheriting a
silent default. Run independent continuations in parallel under one compute
owner, using available Sketch5 capacity and explicit lane/memory assignments.

Game caps are censored outcomes, not draws for learning. Process/clock failures
are reliability failures, not strategic losses to silently remove from the
record. Any protocol, observation-isolation or reconstruction failure stops for
review; do not reroll failed parents. Successful data collection establishes
feasibility and cost only, not a prediction or strength improvement.

## Before a learned evaluator

First compare predicted action values with continuation distributions, reporting
uncertainty and the fact that values depend on the frozen continuation policy.
An occasional reversal cannot prove the search was wrong: private beliefs and
optimal-adversary values differ from outcomes on one actual world against one
policy. The next larger collection should span an opponent population and
independent game families, with train/validation/test grouping fixed before
fitting. All branches, both colors and repeated histories from a family stay
together. No confirmation or future strength-test games become training data.

Compare calibrated existing scores, current-observation features, and authentic
history/belief summaries under equal fitting rules. Only a separately registered
held-out improvement with an acceptable CPU inference budget justifies a model
screen. Root information-state prediction is the initial interface; it cannot
be copied to every sampled search leaf. Joint-history-consistent hypothetical
leaf construction is a later requirement before a learned frontier evaluator.
The earlier sampled-board feature model's negative result remains preserved.

This updates the useful parts of
[the earlier evaluator data proposal](fog-evaluator-data-next-2026-10-25.md);
its historical sequential-compute restriction is superseded by the user's
current parallel Sketch5 policy. No default, arena upload, automation restart
or claim of top-five performance follows from this design.
