# Completing initialization before refining the search

The root-only initializer passed all 48 diagnostic decisions and its standalone
wire launch, including both original failed positions. A fresh eight-game safety
cohort still failed: the candidate made one unchecked emergency decision with
32,172 current boards after successfully seeding all 128 roots. Both four-game
safety cells scored the same as the prior cohort: 0/4 against v5, 2/4 against its
parent. There were zero actual forfeits and no normal-clock games. Preserve all
evidence in `results/sketch5-bootstrap-growth-games-2026-11-18-v1` and its review
`results/local-bootstrap-growth-safety-review-2026-11-18-v1.json`.

The first-pass setup has another evaluator phase: the Resolve gadget constructs
per-world opponent baseline values. Its uncovered-world C.1 fallback can call
Stockfish after root initialization. The observed error was another Stockfish
deadline before any policy was saved; the source shows these calls still used
the full search deadline. The trace does not contain a stack at the cancellation,
so this localization is a source-based inference. The new diagnostic explicitly
injects cancellation in that baseline phase, in addition to root initialization.

The new candidate wraps only that expensive uncovered-world leaf evaluation
before the first saved solution. It shares the root initializer's soft deadline.
It retains existing cached Stockfish values and cheap terminal/invalid-board
handling. The surrounding blueprint continues to prefer previously solved values
and apply the existing C.1 floor `max(opponent_leaf_value, -previous_own_value)`.
No fabricated material value enters the Stockfish cache. Expired fresh evaluations
use the existing terminal-aware material estimate, with separate telemetry.
Unrelated engine errors still fail. The native solver, evaluator binary, roots,
guards, private belief and turn clock are unchanged.

This is an explicitly measured approximation under time pressure, not a claim
of a faithful new blueprint or exact value equivalence. High-budget default-off
parity and equal-work memory/comparator parity remain gates. Both root and
blueprint forced cancellation must match their explicit material controls.

The opt-in packages are Fogitos Memory Growth 128 RC3 and its same-initialization,
node-limited comparator Fogitos Bounded Initialization 128 RC2. The qualification
protocol is `benchmarks/plans/sketch5-bootstrap-complete-qualify-2026-11-18-v1.json`:
70 decisions across three observed failure histories and two new private-history
positions, four pinned diagnostic lanes, one startup slot, plus standalone wire
and independent artifact review. A fresh eight-game safety gate precedes the
two 24-game 180+2 comparisons. Planned fresh seeds are 131819401–402 (safety) and
131819501–512 (normal). Any failure stops admission and remains recorded; no
historical result is relabeled or rerun. Neither the default nor the submission
changes automatically.

The user's resumed goal remains active. The current foreground work is completing
this bounded-memory search experiment; both automations remain paused. The two
additional designs in `memory-growth-and-v5-audit-2026-11-18.md` remain separate,
unimplemented experiments, not claimed improvements.

The profiling panel should also separate root-policy readout and repeated king-risk
scans from equilibrium work. `_union_root_action_keys` crosses the native boundary
for every root on a readout; the independent king-risk table is recomputed when
the saved top action changes, although its sampled boards and legal actions are
constant within a turn. A future exact optimization could return a single native
policy snapshot and reuse a complete risk-count table keyed by the current
endpoint, digest and action set, while refreshing the value-dependent decision.
That requires exact output parity and measured time attribution before games.
It must never reuse an incomplete risk table, change which worlds were sampled,
or carry counts across observations. No such optimization is implemented here.
