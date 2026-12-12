# Retained-belief capacity diagnostic — November 4, 2026

This independent Mac diagnostic asks whether retaining more unfinished belief
continuations and current boards prevents exhaustion within the existing Misty
Idle Budget update deadlines. It does not modify the running Linux time-allocation
cohort, combine timing profiles, or enlarge the search tree.

**Result: completed; usefulness gate failed.** The isolated build, six parity
probes and 20 private-history replays passed integrity checks. Across 604 replay
decision endpoints, the larger capacity did not improve availability in any of
the four held-out streams. No controller integration or games are admitted.

## Motivation

In the completed material-guard safety game `normal-2142201-black`, the bot
accumulated about 1.93 million dropped continuations before its retained belief
finished empty at ply 43. It then made eight emergency moves despite ample clock.
These are dropped queue entries, not a count of distinct actual possibilities.
The observation supports testing retention, but does not prove that the omitted
true trajectory would survive at a larger limit or that a larger queue would
finish useful work in time.

## One change

The candidate permits an explicit capacity of 1,048,576 instead of 262,144, for
both pending continuations and current outputs. The isolated Rust build changes
only the constructor's maximum-capacity admission condition. Queue ordering,
hash-based retention, rule semantics and native work quanta remain identical.
The default argument remains 262,144. Neither the installed Mac library nor any
frozen Linux artifact is overwritten.

The diagnostic uses the frozen parent's clock formula: at most five seconds per
turn; an ordinary belief allowance of `min(1, 0.30 * turn_allowance)`; and idle
recovery only while no current board is available, preserving one second for
search and the existing commit reserve. It deliberately does not run search.
A later controller test, if justified, must preserve 32 search roots, 8,192 tree
nodes and depth-one leaf evaluation.

## Registered test

Protocol: `benchmarks/plans/macos-misty-belief-capacity-2026-11-04-v1.json`.
Runner: `benchmarks/misty_belief_capacity/study.py`.
Output: `results/macos-misty-belief-capacity-2026-11-04-v1`.

The five streams comprise the development loss and the candidate's private
histories from both colors of the second moderate and aggressive timing pairs.
Only private observations, recorded own moves and received clocks are exported.
Probe inputs contain neither full boards nor opponent moves. Each prefix starts
at the initial chess position and runs to at most ply 60 without re-rooting.
The four held-out streams were selected by their registered game order, not
their outcome. Development results do not enter the usefulness gate.

Two repetitions reverse the parent/candidate execution order, using the same
fresh enumerator seed for each matched stream. Two smaller fixed-work prefixes
first require exact parity between the frozen library, the rebuilt default-cap
library and the larger-cap library. All work is sequential under the local
compute lock, nice 10, two Rust build workers and a six-GiB process-tree RSS
watchdog. The total wall allowance is 3,000 seconds.

The usefulness gate requires capacity activation and fewer empty endpoints in
both repetitions of at least two held-out streams. Aggregate empty and
finished-empty counts must not increase in either repetition. Every sampled
current board must reproduce the private observation and legal moves; queue,
endpoint, memory and deadline checks must pass. A gate failure preserves all
results and admits no games or rerolls. A pass only supports a separate
full-controller safety study.

## Interpretation limits

These are forced historical actions and recorded clocks, not alternative games.
The bot could choose different actions with different search input; this study
cannot estimate win rate. Empty-endpoint counts measure availability, not true
posterior coverage. Root sampling and diagnostic queue audits happen after the
charged update and are unavailable to a playing policy. Mac timings do not
validate Linux resource use, and a larger pool can increase processing costs.

The separate timing cohort remains frozen on Idle Budget as requested.

## Completed evidence

The run used 969 source/input pins and 28 child processes. The completion review
verified all closed attempts, native and source identities, exact small-prefix
parity, private-input seals and result counts. There were zero technical failures.
Maximum sampled process-tree RSS was 0.668 GiB; the largest native-slice overrun
was 1.51 ms, below the registered 50 ms limit. This memory observation is for
enumeration-only Mac probes, not a complete bot with search and Stockfish.

| Private stream | Parent empty turns, repeat 1 / 2 | Larger empty turns, repeat 1 / 2 |
| --- | ---: | ---: |
| Development Black 2142201 | 9 / 0 | 11 / 11 |
| Held-out moderate White 2123202 | 0 / 0 | 0 / 0 |
| Held-out moderate Black 2123202 | 0 / 0 | 0 / 0 |
| Held-out aggressive White 2123302 | 0 / 0 | 0 / 0 |
| Held-out aggressive Black 2123302 | 0 / 0 | 0 / 0 |

Capacity activation did occur: the held-out moderate Black stream retained up
to 520,809 current boards, compared with the parent's 262,144 limit. Both were
usable at every sampled turn. It therefore does not satisfy the registered
availability-improvement criterion. These held-out streams did not reproduce
exhaustion, so they also cannot establish that larger capacity never helps it.

The development stream shows a more concrete cost. From ply 37 onward, the
larger version had zero current outputs while retaining roughly 0.76–1.05 million
pending continuations. It stayed unfinished through ply 57 in both repetitions.
Its update work totaled about 50.2 seconds in each run. The parent used 13.8 and
14.8 seconds: the first run finished empty at ply 41, while the second retained
usable boards and completed its pending work at ply 47. Both cases obeyed the
same per-turn rules; total realized compute differs because idle recovery is
triggered only by an unfinished empty output. More lifetime compute is therefore
an observed consequence of this controlled policy, not a matched-work claim.

The parent discrepancy is preserved, not rerolled. Inputs and enumerator seed
were identical, but wall-time slicing stopped at different intermediate states.
The existing bounded scheduler then faced different work when observations
arrived. It is evidence of timing-sensitive retained support, not proof of which
hidden trajectory was lost. No actual-board membership oracle was used.

The mechanism to investigate next is the cost of bringing pending work to the
latest observation, before another retention increase. No new scheduling change
has been implemented or launched. The material-guard optimization and the live
timing cohort remain separate experiments.

Primary result files:

- `results/macos-misty-belief-capacity-2026-11-04-v1/gate.json`
- `results/macos-misty-belief-capacity-2026-11-04-v1/completion-review.json`
- `results/macos-misty-belief-capacity-2026-11-04-v1/comparisons.json`
- Per-repetition `rows.json` files preserve every endpoint, roots, queue counts,
  digest, elapsed update time and Idle Budget recovery report.
# Retrospective scheduling check, November 4

A read-only comparison of all 40 closed historical replay processes from this
study and the own-event-fusion study helps separate two possible explanations.
The 604 capacity endpoints contained 22 unfinished-empty outputs; the 912 fusion
endpoints contained three. Every one had a positive native transition-counter
increase during that update, ranging from 17.27 million to 45.63 million.
These are correlated endpoints from only two private histories, not 25 independent
failures or game results. All 40 saved row digests match their completed results.

The probe appends the received observations before advancing the cursor. In both
native variants, `step` must finish transferring old outputs before it can process
a transition; no further append occurs during that advance. Therefore these
outputs were not still blocked behind an unfinished transfer at the end of the
update. This does not measure time spent transferring, establish that a compatible
retained path remained, or distinguish queue eviction from unsuccessful branching.
Finished-empty outputs remain a separate failure class.

Do not implement transfer interleaving solely to explain these empty outputs.
The more discriminating next measurement is where useful current-frontier paths
disappear: initial transfer eviction, later descendant eviction, or observation
rejection. It should precede another retention change. Existing failed gates and
the two live strength cohorts remain unchanged.

Evidence: [counter summary with 89 input hashes](../results/misty-belief-flow-review-2026-11-04/summary.json).
This analysis reads existing counters and source; it launches no native code,
simulation, tests, or games and uses no referee-board labels.

