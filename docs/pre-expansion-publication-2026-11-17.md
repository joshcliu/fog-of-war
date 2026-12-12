# Preserve a completed pass before expanding again

The native-policy safety cohort completed eight games without forfeits, scoring
2.5/4 against Growth RC2 and 1.5/4 against v5. One game failed the safety audit:
Growth RC2, the comparison bot, reached its Stockfish deadline at ply 34 with
860 current belief boards but no saved solver decision. It played an emergency
Ra1-a2 and later lost. The worker correctly stopped before any normal games.
The error and every outcome remain archived; these are short-clock results,
not evidence of improved playing strength.

The trace reports 128 completed atomic expansions and zero published iterations.
It does not identify the exact interrupted evaluator call. Code inspection does
establish a vulnerable boundary: each solver iteration performs its equilibrium
pass, then attempts a cancellable expansion, then increments the completed-pass
counter and publishes a checkpoint. An interrupted expansion can therefore hide
a pass that already completed. This is a real ordering defect, independently of
whether it alone caused the observed natural deadline.

The opt-in repair moves the existing first/every-32-pass publication point before
expansion. It counts each completed equilibrium pass exactly once. It keeps the
same evaluator, root sample, expansion order, native implementation, clock and
memory limits. Both Growth RC2 and Native Policy RC1 receive separate patched
packages, allowing a future comparison to retain the same publication mechanics.
The source flag `ENABLE_PRE_EXPANSION_CHECKPOINT` defaults off.

Before games, four predetermined private histories from the closed safety batch
are tested on both parents. Original, patched-disabled and patched-enabled runs
use 64 passes for semantic comparisons. Disabled output must match the parent;
enabled output must preserve its move, roots, tree size, pass count and action
values. A fourth run uses the unchanged short-clock formula at 30+0.5 and must
return a legal, king-checked search decision within its budget.

For the first two histories per parent, an actual-controller fault interrupts
the first expansion after a native equilibrium pass completes. The original
must reproduce loss of the completed pass, while the repaired package must
publish its first-pass decision with matching private endpoint and king checks.
All four comparisons, eight injected runs and both standalone package launch
checks must pass. Inputs contain only private observations and own actions.
Four pinned CPU lanes run under the parent compute/source lock. No games or
automatic continuation are part of this qualification. Any failure is preserved
and stops admission; failed cases are never silently rerolled.

This repair does not make initial root evaluation interruptible, preserve every
intermediate pass, retain incomplete evaluator batches, or reuse a tree across
turns. It fixes one precisely identified loss-of-work boundary. Those remaining
limits must stay visible rather than being described as “never losing anything.”

Evidence:

- `results/local-native-policy-safety-failure-2026-11-17-v1.json`
- `benchmarks/plans/sketch5-pre-expansion-qualify-2026-11-17-v1.json`
- `benchmarks/compiled_reach/pre_expansion_checkpoint.py`
