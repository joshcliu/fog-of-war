# Learned dual-root search: diagnostic did not advance

The locked Sketch5 diagnostic completed all 49 processes. Its analytic contracts
passed, but the private-controller applicability gate failed: only **1 of 15
contexts** activated the blend, with **zero changed internal policies and zero
changed final moves** relative to the unboosted Resolve control. No game stage,
additional contexts or reroll follows. This is a negative applicability result,
not evidence that the candidate loses games or that the paper's algorithm is
ineffective.

Closed-artifact inspection verified all 392 source/input pins, the private-input
hash, all process outcomes, two exact disabled-feature comparisons, and every
recorded decision/fingerprint. Decision calls ranged from 0.027 to 0.371 seconds;
none exceeded the registered budget. Native identities were checked by the
remote runner before and after each process, rather than independently executing
the Linux binaries on Mac.

The synthetic safe root game improved its worst margin from 0.2 to 0.499868,
near the known optimum of 0.5. The infeasible game retained the Resolve optimum
within 0.01. These validate the intended arithmetic in the fixtures. They do
not demonstrate practical benefit on the selected saved-root contexts.

The one active context was Idle Budget 72120502 White, ply 64. It blended for all
64 iterations but still published `f2f4` with the same internal policy as the
unboosted control. One different context, Adaptive 72120102 Black, ply 21,
changed from the frozen parent's `d8b6` to `c6d4` in both unboosted arms. That
difference is attributable to removing severity boosting, not the new learner.
The control is not a selected candidate and does not receive games.

Evidence: [registered gate](../results/sketch5-dual-root-diagnostic-2026-11-07-v1/gate.json),
[closed inspection](../results/coverage-followup-2026-11-07/dual-root-closed-review.json),
[read-only review script](../benchmarks/misty_dual_root/closed_review.py).

## Original hypothesis

The new hypothesis concerns the search objective, not another final-move guard.
The [Obscuro pseudocode, Figure 10](https://arxiv.org/html/2506.01242v2#S0.F10)
maintains a root learner that selects among opponent information sets, alongside
the Resolve entry/exit learners. Its root weights continuously blend these two
strategies. This retains optimization pressure when Resolve exits everywhere.

The frozen Misty parent implements the entry/exit learners but lacks that learned
root selector. Its disabled, one-shot worst-world switch was previously tested
and failed its applicability gate; that result remains unchanged. The new
candidate learns a distribution over roots and uses the continuous blend. It
uses RM+ for both root layers, retaining the parent's update family rather than
claiming the paper's predictive RM+ implementation. It is not a full Obscuro
reproduction or a theoretical full-game safety guarantee.

## Isolated change and attribution control

The candidate replaces the complete root weighting rule on the frozen Linux
combined-correctness, Idle Budget, catastrophe-shortcut parent. It disables the
existing severity multiplier, which would otherwise distort the Maxmargin
objective. A separate unboosted Resolve-only arm isolates that removal from the
new learner/blend. That arm is a diagnostic control, not a second selectable bot.
All beliefs, search roots, expansion statistics, leaf values, commit guards,
blueprints, clocks and native binaries remain unchanged. The public opt-in flag
is `--dual-root-gadget`; without it the existing adapter is called unchanged.
It is not combined with seeded-transfer ordering or the failed fixed-material
threshold candidate.

For opponent-POV values `v[j]` and alternate values `g[j]`, the Maxmargin root
learner receives `v[j] - g[j]`. If `f[j]` are Resolve follow probabilities,
`a[j]` its existing prior, `z[j]` the learned Maxmargin distribution, and
`p = max(f)`, the resulting weights are `p*a[j]*f[j] + (1-p)*z[j]`.
They are intentionally not normalized. Root state is new for every solve.

## Gates before any games

The diagnostic first checks independent vector regret arithmetic, permutation
equivariance, invalid-update atomicity, endpoint blend cases, fresh-state reset,
disabled adapter delegation, and restoration after exceptions. Two analytically
solvable root games require recovering the safe mixed optimum within 0.01 and
preserving the infeasible Resolve optimum within 0.01 after 8,192 iterations.
These synthetic mechanisms are not playing-strength evidence.

The private-controller stage selects the second completed game of each color
against each of the five frozen opponents, without outcome filtering. It uses
the first eligible searched turn at or after plies 20 and 60, deduplicated,
without replacements. Inputs contain private observations, recorded own moves
and saved hypothetical roots only. Original full beliefs, mixed policies and
previous blueprints cannot be reconstructed; each case is explicitly rerooted
as a development diagnostic.

Compare the frozen parent, unboosted Resolve, and the dual-root candidate at
64 fixed iterations with fresh matched seeds starting at 72710101. The first
two cases also require complete default-off fingerprint parity. Every case must
finish legally with completed guards, no evaluator failures and the existing
180+2 turn budget. At least 12 cases, four blend activations, two changed internal
policies versus the unboosted control, and one changed final move are required
for applicability. This is deliberately separate from a strength criterion.

A failed mechanism, integrity or applicability gate stops the candidate without
games, replacement cases or rerolls. A pass admits separately registered real
history/clock safety and then fresh strength screens; it does not dispatch them
automatically. Frozen artifacts, defaults, previous failed experiments and the
live Mac screen are preserved.

Protocol: `benchmarks/plans/sketch5-dual-root-diagnostic-2026-11-07-v1.json`.
Output: `results/sketch5-dual-root-diagnostic-2026-11-07-v1`.
Sketch5 job: `sketch5-dual-root-diagnostic-v1`.
The source/compute locks, CPU affinity 126/127/254/255, nice 10, 8 GiB address
space and 6 GiB RSS caps apply. The whole diagnostic has a 30-minute wall limit.
