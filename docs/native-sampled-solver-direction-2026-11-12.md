# Native sampled-solver direction

Status: implemented and completed. The native diagnostic passed correctness but
failed its equal-time usefulness gate. See
[complete results](native-sampling-results-2026-11-12.md). Preserve both Python
failures and this native result; no playing integration follows. The design
below records the tested hypothesis. The next direction is
[private-history continuation values](continuation-value-direction-2026-11-12.md).

The bounded new hypothesis is that compact native storage and cheaper per-pass
updates can preserve external sampling's lower error per visited node while
making it useful at equal time. The measured work advantage (median gap ratio
0.640) and time disadvantage (2.226 times dense at equal work) motivate this
implementation question; they do not answer it.

Port both dense alternating ordinary CFR and the external-sampling variant to
the same native representation. Use indexed arrays for nodes, information sets,
actions, regrets, average sums and policy scratch space. Keep explicit shared
information-set actions, root chance weights and complete two-player publication
boundaries. No added heuristics, clipping, prediction, root gadget, different
frontier values, action pruning or neural model. Do not compare a native sampled
implementation only against the slower Python dense reference.

Before timing, expose deterministic raw-delta and chosen-sample operations.
Require parity against the independent Python path oracle, including unequal
chance/draw weights and shared opponent information sets. Check complete training
trajectories under explicit sample schedules, not identical RNG seed labels
across different RNG implementations. Verify exact visit counts, legal policies,
perfect recall, average-strategy normalization and small-game convergence.
Use release and sanitizer/regression checks under the compute lock.

Then preregister fresh seeds and paired equal-time/work comparisons. Keep the
eight old graphs as openly declared development fixtures. Include an explicit
plan for independent private graphs before any playing integration. Record the
costs of policy construction, traversal, regret/average commit and readout,
without treating instrumented timing as uninstrumented throughput. Match both
arms' compiler flags, CPU lanes and useful resource budgets. Define the minimum
gain and stopping rule before results, rather than running until one setting wins.

Only a measured native gain justifies a separate root-gadget and expanding-tree
qualification. Full-game screens against a matched dense candidate and frozen
Fogitos v5 follow their own safety and provenance gates. The existing bot stays
unchanged throughout this diagnostic. This work addresses solver throughput;
belief-model bias and leaf-value quality remain distinct possible limits.
