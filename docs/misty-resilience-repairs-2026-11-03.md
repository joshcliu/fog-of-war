# Private emergency decisions and evidence-gated guards

These are opt-in repairs on the frozen idle-budget Misty parent. Frozen bots,
native binaries and submission defaults are unchanged. The user's revised goal
is at least 18/24 in fresh balanced-color games against the frozen Linux
incumbent and other strong stored opponents; old exploratory scores do not
satisfy a new validation cohort.

## What we reused

The C++ bot already has an observation-only fallback in `native/adaptive.hpp`.
It values captures, promotion, development, visible attacks and repetition.
The new `--private-emergency` arm adapts it to Misty's existing private legal
actions. It takes visible king captures first, distinguishes known-clear sliding
attacks from rays through unknown squares, avoids certain visible king loss
when alternatives exist, then uses the native material/positional score. Unknown
squares are never presented as a complete compatible board. Precomputation is
limited to 20 ms or 2% of the ordinary turn budget, whichever is smaller, and is
charged inside the existing deadline. A scored action survives interruption.

This is a small policy that remains usable after both beliefs exhaust. It does
not reconstruct a posterior or claim hidden king safety. The separate auxiliary
recovery experiment (58/100) supplied validated modeled worlds; the older compact
scenario-search bot (10/24) was another mechanism and is not transplanted here.

## Guard arbitration

`--evidence-guard` checks the material and catastrophe proposals against the same
completed independent king-risk table. It preserves an available visible royal
capture and rejects changes with both higher sampled king risk and no better
search value. Value improvements without increased sampled king risk are allowed.

Other safety overrides require the original action's 99% Wilson lower risk
bound to be at least 10%, the proposed action's upper bound to be below that
lower bound, and value within the existing 0.20 band of the best searched action.
These are fixed research thresholds, not tuned from win rates. The intervals
describe sampling from the retained belief, not calibrated actual-game risk.
Incomplete/stale/unsupported tables cannot authorize an override. Rejected
guards restore RNG state and keep the previously completed legal action.
The existing final-output and interrupted-guard audit contract is preserved.

## Independent backup: implemented, failed its mechanism gate

`--shadow-belief` maintains a separate 4,096-world cursor from the initial board,
with an independent retention seed and the complete FIFO private-event ledger.
It never clones an already depleted main belief. It can supply current roots
only after catching up to the same endpoint and digest; unfinished old outputs
cannot be searched. Updates get at most 100 ms or 5% of the same turn budget.

The injected-depletion integration check worked, but both preregistered real
historical targets failed. In 1643105 White it exhausted at ply 32 before the
target at 38. In 1642109 White it exhausted at ply 28 before target 30. Both
exhaustions were completed and truncated, so extra update time alone would not
restore them. These were separate Mac private-history replays, not reproductions
of the exact Linux process. No alternative seeds were tried. The shadow feature
is excluded from the strength candidate and was not rerun in V2.

This is evidence against simply adding another smaller pruned pool for these
cases. A future reconstruction hypothesis must change the representation or
retain discarded continuations/checkpoints, with its own bounded mechanism
gate. Current recovery cannot promise never to exhaust.

## Development results

[V1 protocol](../benchmarks/plans/macos-misty-resilience-diagnostic-2026-11-03-v1.json)
and [results](../results/macos-misty-resilience-diagnostic-2026-11-03-v1/gate.json)
preserve the failed backup gate. Its tested source is archived in that output.
V1 passed its declared development checks but did not exercise the generic final
decision audit. Code review found missing final-output telemetry in the new
guard; V2 repairs it and also explicitly protects an already-selected royal
capture. This was a diagnostic coverage gap, not a failed strength game.

[V2 protocol](../benchmarks/plans/macos-misty-resilience-diagnostic-2026-11-03-v2.json)
and [results](../results/macos-misty-resilience-diagnostic-2026-11-03-v2/gate.json):

- Ten regression checks passed, including unknown rays, expired budgets,
  current legal actions, stale tables, support identity and royal priority.
- All 81 recorded emergency turns were legal and fully scored, with maximum
  local scoring time 0.824 ms. The action changed in 79; a change is not a win.
- The visible e1-rook case chooses `Qxe1`/`Bf1`, the promotion case chooses a
  queen, and the h1-rook case captures that visible rook. The last case still
  has a fatal hidden attack; it is not counted as a saved game.
- Six full-controller probes passed, including default-off exact fingerprints,
  each repair separately, their combination, and interruption after a completed
  iteration-64 policy. All passed the existing decision audit.
- No strength games ran. These are development cases with one opening controller
  fixture and an injected search expiry, not held-out tactical validation or
  Linux timing evidence. Actual process-tree RSS was monitored; macOS does not
  validate the Linux address-space measurement.

## Combining old ideas and next evaluation

The parent already adapts up to five seconds per turn, preserves completed search
work, and spends unused belief time when enumeration is still unfinished. These
remain enabled. More search depth is a separate existing hypothesis: local
diagnostics showed greater depth but fewer completed iterations. It has not
shown a strength improvement and is not silently added here. Increasing starting
worlds likewise trades depth/iterations for coverage and needs its own comparison.

The prepared [Linux preflight V2](../benchmarks/plans/sketch5-misty-resilience-preflight-2026-11-03-v2.json)
keeps the unchanged source/compute locks, two pinned physical cores, 8 GiB address
space limit, 6 GiB measured memory gate, zero GPUs and host-admission limits.
At 18:29 UTC, no research job was live, but load 595.8 and CPU pressure 54.04%
exceeded 192/10%. The Linux preflight was not launched on that overloaded host.

After it passes, register fresh short-clock safety and complete 24-game arms for
emergency only, guard only and their combination against the frozen parent.
Do not include the rejected shadow arm. Select only after every eligible arm
finishes and count every failure. Then lock one candidate for fresh 24-game
balanced-color checks against frozen native Adaptive, auxiliary recovery, earlier
resolve Misty and idle-budget Misty. Require at least 18/24 against each for the
revised goal, with no forfeits and clean clocks/provenance. Keep selection evidence
separate from this validation, report paired uncertainty, and preregister an
independent replication before proposing a default. The original stopped
100-game evaluation stays stopped.

## Full launch path and registered selection cohort

The [local harness protocol](../benchmarks/plans/macos-misty-resilience-harness-2026-11-03-v1.json)
completed six short referee games, one of each color for all three repair arms.
All 72 decisions passed the actual startup, private-wire, clock, legal-action,
idle-budget and repair-specific audits. Each game stopped at its declared
12-ply limit; these draws are not strength results. Peak measured aggregate RSS
was 1.06 GB. The Linux parent's unavailable `/proc` virtual-memory telemetry was
explicitly excluded from local VM validation; raw metrics remain preserved.
See the [harness gate](../results/macos-misty-resilience-harness-2026-11-03-v1/gate.json).

Before dispatch, code review found that the unexecuted Linux preflight V1
incorrectly required the unrelated descendant-search job to have succeeded.
That earlier job failed host admission and was verified absent. V2 instead
requires its exact reviewed `failed`/exit-1 state and checks that its PID does
not contain that job command. It still requires the successful parent study.
All host limits and candidate sources are unchanged. Seven dependency cases
and the full cohort harness checks passed; the six completed wire games were
retained, never rerolled. The [explicit amendment audit](../results/macos-misty-resilience-harness-amendment-2026-11-03-v1/gate.json)
binds those tests to the revised, still-unexecuted cohort.

The [registered Linux selection cohort](../benchmarks/plans/sketch5-misty-resilience-screens-2026-11-03-v2.json)
has three arms: emergency, guard, combined. Each receives four short-clock
safety games, four normal-clock truncated safety games, then 24 full 180+2 games
against the same frozen idle-budget parent: 96 attempts in total. The runner
rotates arm order by pair, uses disjoint seed ranges, and forbids selecting before
all eligible screens finish. Select at most one clean arm reaching 15/24, highest
points first; ties prefer emergency, then guard, then combined. This threshold
selects an experiment for fresh validation; it does not satisfy the revised
18/24 multi-opponent goal. No automatic 100-game run or default promotion follows.
