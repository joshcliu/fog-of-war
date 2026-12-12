# Paired action continuations: completed, with weak ranking evidence

All 15 private-history qualifications and 240 continuations completed on Sketch5.
The independent audit passed all rules, private inputs, paired initial states,
clocks, source hashes, outcomes and startup limits. There were no forfeits,
infrastructure failures or censored outcomes. This is a development diagnostic,
not 240 strength games between different bots and not a trained model.

The historical score table agreed with the observed action ordering in six
positions, reversed in five, and tied in four. The score-favored action's mean
advantage was only **1.25 percentage points**, with a descriptive family-bootstrap
95% interval of **−5.47 to +6.67 points**. This sample does not establish useful
out-of-tree ranking accuracy. It also does not establish that the actual solved
policy is wrong: its action can differ from the historical score maximum.

## Protocol and complete outcomes

The [registered protocol](paired-action-continuations-2026-11-12.md) selected
15 positions from eight completed balanced match families, without looking at
their outcomes. Each compares the recorded move with the highest-scored other
privately legal move. Eight paired seeds per position were fixed before play.
Both sides use unchanged frozen Linux v5, reconstructed cold from their own
observations and moves. The forced first action is free and receives +2 seconds;
subsequent turns use the inherited normal clocks and production policy.

The alternatives are selected from `kingGuard.values`, a historical search
readout. They are not necessarily the solved policy's runner-up actions. Values
are on the existing utility scale, not calibrated win probabilities. Choosing
the alternative this way was fixed in advance; it must not be retrospectively
changed to obtain a cleaner outcome.

| Parent | Recorded action: points /8 | Alternative: points /8 | Historical score order vs outcome |
|---|---:|---:|---|
| Pair 1 Black, ply 25 | `a8b8`: 3 | `e8g8`: 3 | Outcome tie |
| Pair 1 White, ply 24 | `g5f6`: 1 | `g5h4`: 0.5 | Agrees |
| Pair 2 Black, ply 25 | `b7b5`: 1.5 | `e6e5`: 3 | Agrees |
| Pair 2 White, ply 24 | `h2h3`: 5 | `a1d1`: 4.5 | Reverses |
| Pair 3 Black, ply 25 | `b7c6`: 3.5 | `e7e2`: 1 | Agrees |
| Pair 3 White, ply 24 | `c3d5`: 2.5 | `a1c1`: 4 | Reverses |
| Pair 4 Black, ply 41 | `f8b4`: 1.5 | `f7f6`: 1 | Agrees |
| Pair 4 White, ply 40 | `h1e1`: 0.5 | `b2b4`: 1 | Reverses |
| Pair 5 Black, ply 41 | `f6d7`: 0 | `d6b4`: 0 | Outcome tie |
| Pair 5 White, ply 40 | `f3d4`: 6.5 | `a1e1`: 4.5 | Agrees |
| Pair 6 Black, ply 61 | `c8c7`: 7 | `f8b4`: 7 | Outcome tie |
| Pair 7 Black, ply 61 | `e6b6`: 3 | `h8g7`: 0 | Reverses |
| Pair 7 White, ply 60 | `f2f3`: 1.5 | `e1c1`: 1.5 | Outcome tie |
| Pair 8 Black, ply 61 | `e8e6`: 5.5 | `a5a4`: 6 | Reverses |
| Pair 8 White, ply 60 | `g1f1`: 6 | `g1g2`: 6.5 | Agrees |

The recorded actions scored 48/120, versus 43.5/120 for the alternatives, each
against the same continuation policy. Their mean paired difference was +3.75
percentage points, family-bootstrap 95% interval −1.95 to +9.77 points. These
are outcomes from uneven starting positions, not head-to-head bot win rates.

Only one parent had the same strict ordering in both four-seed halves; five
changed sign and nine had a tie in at least one half. Most per-parent intervals
include zero. The intervals are descriptive, based on only eight repeats and
eight families, and are not corrected for multiple comparisons. No parent,
seed, draw, failure or empty-belief episode was removed from the analysis.

## Concrete replay findings

Examples were selected by the saved analysis rule: largest absolute reversal,
largest agreement, then the first distinct unstable comparison. For each action,
the detailed examples use the first seed of each terminal outcome. They are
post-decision explanations, not additional selection tests.

**Pair 7 Black: the actual policy avoided the score table's trap.** At ply 61,
the historical values were −0.248 for `e6b6` and +0.390 for `h8g7`. Black could
see the white rook on g7, but the supporting white rook on g1 was hidden. Taking
the rook with the king allowed `g1g7`, ending all eight forced branches
immediately. The original search selected `e6b6` without any final guard
changing it; that move scored three wins and five losses. Its original 24-world
guard sample represented the king danger in 4/24 worlds for `h8g7`, versus 0/24
for `e6b6`. Thus this is not evidence that a new guard should override the
original decision. It shows why raw historical action scores should not be
treated as the solved strategy or a calibrated training target.

The later play still has flaws. In the first `e6b6` continuation, White replied
`c3b4`, and Black then played the same fatal `h8g7` at ply 63. Its main belief
was nonempty (286 worlds), and the risk appeared in 4/32 search roots and 57/286
independent guard worlds. The material guard first changed the action to
`d8c8`, then catastrophe pruning changed it back. This is a represented-risk
decision failure, not an empty-belief fallback. The previous monotonic-guard
screen already failed at 12.5/24; this example does not retroactively make that
repair a stronger bot or justify silently resuming it.

**Pair 3 Black: the preferred capture does better, but continuation noise is
large.** `b7c6` takes a visible knight and scored 3.5/8, versus 1/8 for
`e7e2`, which takes a visible bishop. Every latter branch began with White's
`d1e2` queen recapture, followed by a forcing exchange sequence. Outcomes still
included draws and wins in the knight-capture branch. One sampled loss had the
true board among all 12 search roots at the fatal decision, but the actual board
offered no immediate king escape by then. Attribution to only the last move or
only root coverage would miss the earlier deterioration.

**Pair 1 Black: some variability comes from reconstruction, not the branch
action.** Both actions scored 3/8. In two paired seeds, White's reconstructed
belief was already empty at ply 25, before either action. White then played
the emergency `a2a3` in both branches and lost all four continuations. Other
seeds searched normally and made different replies, including promotion after
castling. Removing the four weak-policy outcomes would be post-hoc filtering;
they remain in every reported total. They expose a limitation of cold-history
continuations as labels for an earlier live decision.

## Belief and compute accounting

There were 13,058 subsequent decisions: 12,554 search decisions and 504 emergency
decisions with empty belief. Forty-eight continuations encountered an empty
belief somewhere. Across 240 distinct `(parent, paired seed, actor)` restoration
states, three were initially empty, affecting six action branches. These 240
states were each instantiated twice across actions: 480 actual continuation
actor restorations, plus 60 qualification restorations. The declared restoration
gate required a completed endpoint and exact paired state, not a nonempty set;
this behavior is allowed by the frozen policy and was retained.

136 of the distinct reconstruction histories reached the 262,144-world cap.
This is descriptive accounting, not proof that every capped state lost the truth.
No hidden board was supplied to actors; full boards are used only afterward to
check rules and explain replay events. These outcomes estimate the cold
reconstructed policy from one actual hidden world per parent, not a posterior
average over all compatible worlds or an equilibrium value.

The run used 48 disjoint four-logical-CPU lanes (96 physical cores), two startup
slots and no GPUs. Study time was 1,103.30 seconds. Median rollout worker time
was 158.31 seconds; maximum was 483.66 seconds. Summed overlapping worker wall
time was 39,728 seconds, not measured CPU time. Maximum observed worker process
tree RSS was 1.015 GiB. Median charged turn time was 2.794 seconds. All 2,174
incomplete timed guards were retained policy behavior, not dropped records.

## Evidence and next step

- [Independent audit](../results/paired-actions-review-2026-11-12-v1.json):
  76 registered source/input pins, 1,174 remote pins unchanged, 1,173 also checked
  locally; 540 successful actor startups with at most two concurrent.
- [Paired statistics](../results/paired-actions-ranking-2026-11-12-v1.json):
  every seed, per-parent intervals, fixed 20,000-resample arithmetic, family groups.
- [Replay descriptions](../results/paired-actions-gameplay-2026-11-12-v1.json) and
  [reconstruction audit](../results/paired-actions-reconstruction-audit-2026-11-12-v1.json).
- Raw records: `results/sketch5-paired-actions-2026-11-12-v1`.
- [Pre-outcome analysis method](../results/paired-action-analysis-method-2026-11-12-v1.json).
  A passive analysis file named `inspect.py` initially shadowed Python's standard
  module, failing before any audit ran. Renaming it to `gameplay_review.py` fixed
  the import; source snapshots and the repair record are preserved. No experiment,
  actor, seed, result, gate or statistic changed.

The next design should make training targets consistent with the actual
decision state: preserve the private belief/search state that produced a choice,
separate the solved policy from historical score readouts, and qualify repeated
alternative-action outcomes before a larger, grouped collection. A scalable
policy/value model remains plausible, but these fifteen positions are not enough
to train or validate one. No model fitting, strength screen, default promotion
or arena upload follows automatically. Preserve all earlier failed gates.

The public corpus is unchanged at 1,910 games with both teams in the saved
top-20 snapshot. No new public downloads were needed for this study.
