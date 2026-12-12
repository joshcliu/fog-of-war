# Equal-size action-gap sampling — November 3, 2026

**Correction recorded November 4 UTC:** V1's prepared Linux preflight is withdrawn
before dispatch. Its historical tests passed, but a subsequent counterexample
invalidated the general uniform-inclusion claim when scoring completion depends
on the proposal pool. A separate V2 passed seven local correctness checks and
then **failed its fresh utility gate**. No conditional wire games, strength games
or Linux V2 test launched. The original sources, protocols and outputs are retained.

## V2 fresh usefulness result

The [registered utility study](../benchmarks/plans/macos-misty-balanced-roots-utility-2026-11-03-v2.json)
finished all nine initial processes with no integrity failures. Eight unused
source seed groups came from the completed Resolve-throughout and Royal-priority
cohorts, covering both colors. Selection used complete adjacent private endpoints
and support sizes, without looking at outcomes or scalar utility. Each case
reconstructed the support and recorded risk table from private observations and
the player's own action. There were 1,435 retained worlds and 50,842 move/world
oracle evaluations. All 669 source/evidence pins passed; peak measured RSS was
506,036,224 bytes. Ten corruptions of real sampler metadata were rejected.

Each case made 32 calls to the actual V2 sampler with a fresh Stockfish evaluator,
before building a separate full-support scalar measurement table. All 256 outputs
counted, including soft-deadline uniform fallback samples. Comparison used the
ordinary uniform roots drawn on the parent's RNG. The sampler, scoring allowance,
pilot size, root count and decision rules remained unchanged.

| Private case | Worlds | Completed proposals | Uniform error | V2 error |
| --- | ---: | ---: | ---: | ---: |
| 1402101 Black, ply 39 | 150 | 32/32 | 0.00191927 | 0.00119017 |
| 1402103 Black, ply 47 | 128 | 32/32 | 0 | 0 |
| 1402102 White, ply 46 | 363 | 0/32 | 0.00603368 | 0.00491993 |
| 1402105 White, ply 56 | 144 | 32/32 | 0.00076576 | 0 |
| 1532102 Black, ply 109 | 126 | 32/32 | 0 | 0 |
| 1532104 Black, ply 31 | 162 | 32/32 | 0 | 0 |
| 1532101 White, ply 38 | 296 | 0/32 | 0 | 0 |
| 1532103 White, ply 84 | 66 | 32/32 | 0 | 0 |

Mean scalar move-selection error was 0.00108984 for uniform versus 0.000763763
for V2, a 29.9% reduction. Only three cases improved; five tied at zero error,
so the preregistered requirement of at least five improvements **failed**.
No later gate was relaxed. The runner stopped before all four conditional wire
games, leaving their seeds unplayed and prohibiting strength dispatch.

There are two useful limitations. Both 256-world pools exhausted the scoring
allowance every time. All 192 attempts on smaller pools completed. Median sampler
time was 110 ms and maximum 140 ms, with the existing 110 ms UCI reserve inside
the 250 ms cap. Also, 42.7% of the aggregate observed error reduction came from
1402102 White, where stratification never applied. Its different uniform sample
realizations explain that comparison; it is not evidence of a stratification
benefit. The five zero-error ties had differing move values, but both methods
selected the full-support scalar-best move in every tested draw.

This is a finite-support, depth-one scalar diagnostic. It neither measures CFR
quality nor proves the best real-game move, and no win-rate claim follows.
Evidence is in `results/macos-misty-balanced-roots-utility-2026-11-03-v2/`:
`mechanism-gate.json`, `completion-audit.json`, action tables, timed roots and
per-case results. The next bounded question is separate: test whether a fixed
opponent model based on hypothetical private observations predicts the next
private observation better than uniform successor states. That requires fresh
source groups, a proper predictive-score gate and a new protocol; it does not
reopen this failed sampler study. No new model or bot integration is claimed.

## Deadline-selection correction

V1 combined a stratified sample from each successfully scored proposal pool with
an independent global uniform sample after timeout. Completion can depend on
which boards were sampled. This makes the accepted proposal pools unrepresentative,
and the independent fallback does not generally cancel the resulting bias.

An exact rational example has eight possible boards, a uniform four-board pool,
and two final roots. Suppose scoring completes exactly when the pool includes
board 0. Completed pools split into two equal groups and draw one root from each.
V1 gives board 0 inclusion probability 3/8 and each other board 13/56; the intended
probability is 1/4. This is a mathematical counterexample, not a measurement of
the bias magnitude in real games.

V2 draws a uniform proposal pool first. Completed scoring selects eight roots
from each of four equal groups; timeout selects 32 uniformly from that **same
pool**. Both branches have conditional inclusion 32/M for every pool member,
whatever the scoring result. The completion branch is fixed before an independent
final root draw. Therefore `(M/N)*(32/M) = 32/N` also holds for this mixture. The
exact eight-board example gives 1/4 for all boards after the correction.

The separate [V2 runtime](../benchmarks/misty_balanced_roots_v2/runtime.py) and
[sampler](../benchmarks/misty_balanced_roots_v2/sampling.py) use independent pool,
pilot and final-root random streams. They preserve the parent's search-RNG draw
count, subsequent guard sampling and whole-turn deadline. A soft proposal timeout
cannot revert to the independent original sample once a pool exists. There is
no soft deadline rejection after observing the final roots. Whole-turn failure
still propagates; this result does not claim an unbiased policy conditional on
search survival, nor a calibrated hidden-state posterior.

The [correction protocol](../benchmarks/plans/macos-misty-balanced-roots-correction-2026-11-03-v2.json)
completed seven sequential local processes under the compute lock with 640 source
pins and peak measured RSS 495,747,072 bytes. The exact counterexample, per-pool
inclusion identities and default-off controller parity all passed. Real Stockfish
tests interrupted after four evaluations, after an injected delay triggering the
actual deadline, and after all 664 proposal evaluations but before the final draw.
Every interrupted sample exactly matched the same-pool uniform contract; all
controller decisions remained legal and guarded, completed eight search iterations,
and had no evaluator fallback/restart. The enabled fixture completed in 134 ms.
The delay fault intentionally consumed 273 ms including the injected sleep; it
tests cancellation on return, not a guarantee to preempt an arbitrary stalled call.

Evidence is in `results/macos-misty-balanced-roots-correction-2026-11-03-v2/`:
`gate.json`, `completion-audit.json` and each process's decision/result. The V1
withdrawal is recorded separately in its safety output, without rewriting its
old gate or Linux protocol. The subsequent gate used unused private-history source
groups and failed as recorded above; old surrogate gains cannot be transferred to V2.
No search-root count, scoring allowance, pilot size, persistent belief or default
changed. The existing remote cohort remains untouched.

## Historical V1 mechanism result

The isolated, default-off sampler passed its local mechanism gate: 13 processes,
eight private histories from separate source seed groups, 1,359 retained worlds
and 35,755 move/world scores. Estimated scalar decision regret fell from 0.002718
for uniform roots to 0.001641 for balanced strata (39.6%). Seven cases improved;
one worsened slightly. This is diagnostic evidence, not game strength.

- Protocol: [local study](../benchmarks/plans/macos-misty-balanced-roots-2026-11-03-v1.json).
- Results: `results/macos-misty-balanced-roots-2026-11-03-v1/gate.json` and
  `completion-audit.json`; each case includes its private-support action table.
- Implementation: [sampler](../benchmarks/misty_balanced_roots/sampling.py),
  [runtime hook](../benchmarks/misty_balanced_roots/runtime.py),
  [controller](../benchmarks/misty_balanced_roots/controller.py), and
  [opt-in adapter](../benchmarks/misty_balanced_roots/adapter.py).

## What changed and why

The user's suggestion was to spend more sampling effort on dangerous possible
boards without throwing away ordinary possibilities. Earlier static-danger and
extra action-disagreement weighting failed their gates. Plain action-gap
stratification was promising in the last diagnostic; this study tests that
structural idea separately on previously unused source seed groups.

The parent is frozen idle-budget Misty. It is not combined with early-guard,
shield, captor, belief recovery, or a different clock/search-root count. The
option is `--balanced-search-roots`; absent the flag, the adapter directly
delegates to the parent. No default or frozen runtime was changed.

For N retained worlds, draw a uniform proposal pool of
`M = 32 * floor(min(N, 256) / 32)` worlds. If N is below 64, keep the ordinary
uniform search sample. Otherwise:

1. Evaluate all legal moves on eight randomly drawn pilot worlds.
2. Take the two moves with highest pilot means and evaluate their value difference
   on every proposal world. Values are terminal-aware depth-one Stockfish scores;
   orthodox-invalid residual positions explicitly receive a neutral surrogate.
3. Sort by that signed difference and divide into four equally sized groups.
4. Draw eight distinct worlds from each group and shuffle the resulting 32 roots.

Every world in a completed proposal has inclusion probability `8/(M/4) = 32/M`.
Without content-dependent proposal rejection, a uniform proposal implies marginal
inclusion `(M/N)*(32/M) = 32/N`, even when the pilot determines the partition.
V1's timeout mixture does not generally satisfy that premise; see the correction
above. Joint inclusion differs: the sample is spread across different
action preferences. All roots keep equal weights. This claim concerns the
finite retained support, not a calibrated posterior or an unbiased CFR policy.

The persistent belief is never pruned or changed by the sampler. Neither low
Stockfish values nor sampling frequency is treated as evidence that a board is
more likely to be the actual hidden state.

## Deadlines and integration

The original uniform root sample is prepared first using exactly the parent's
search RNG draws. Pool/pilot/stratum draws use a separate deterministic RNG keyed
by seed and private endpoint/digest. Later guard sampling is untouched.

Scoring begins only with at least 1.25 seconds left before the existing search
deadline. It has a 250 ms allowance and checks that 110 ms remain before a UCI
call, covering the configured 50 ms operation cap plus 50 ms protocol slack.
Only a complete proposal at the unchanged ledger snapshot can replace the
uniform roots. A proposal deadline returns the original uniform sample.
Whole-turn/transport errors still propagate; they are not hidden as sampling
successes. The absolute turn deadline and normal search/commit guards remain.

All 32 actual native/UCI sampler calls completed: 33–129 ms, median 81 ms. The
separate full-controller example completed its proposal in 134 ms. These are
Mac measurements; Linux needs its own preflight. Evaluator startup is excluded
from sampler timing, as it already exists in the real controller.

The full-controller default-off fingerprint exactly matched the parent: move,
roots, iterations, tree size, policy, RNG, guard counts and values. Injecting a
proposal abort before scoring also matched. Contracts checked partial-proposal
interruption, stale-snapshot rejection, RNG preservation and hook restoration.
A partial real scoring pass can warm the shared evaluator cache and consumes
time; preserving the fallback root sample does not promise the later timed
search will have an identical policy to a run that never attempted scoring.

## Fresh-history results

Selection used only structural eligibility: complete adjacent private endpoints,
complete predecessor roots, 64–1,000 current worlds, and reproducible legal/risk
tables. Both colors of all seed groups from the three previous sampling studies
were excluded. No outcome or referee position selected a case or entered a
decision. Numerical seeds identify independent source games, not fresh matches.

| Private case | Worlds | Uniform regret | Balanced regret |
| --- | ---: | ---: | ---: |
| parent 1652104 Black, ply 45 | 177 | 0.001446 | 0.000461 |
| parent 1652108 Black, ply 51 | 90 | 0.000049 | 0.000000 |
| parent 1652109 White, ply 30 | 212 | 0.000238 | 0.000162 |
| parent 1652111 White, ply 106 | 129 | 0.001373 | 0.000536 |
| incumbent 1653107 Black, ply 35 | 103 | 0.009786 | 0.005437 |
| incumbent 1653110 Black, ply 93 | 91 | 0.000075 | 0.000090 |
| incumbent 1653108 White, ply 74 | 402 | 0.000171 | 0.000043 |
| incumbent 1653111 White, ply 50 | 155 | 0.008604 | 0.006397 |

Regret here is the difference between the best full-support scalar mean and the
full-support mean of the move selected using the sample estimate. It is not
actual game regret. There are 16 proposal pools and 32 samples per pool per case.
Conditional scalar variance is exact; pool averages and move-choice errors are
Monte Carlo estimates. The average action-gap variance ratio was 0.9185.
Absolute errors are small, and eight source positions do not establish strength.

Two examples explain the signal. At 1653107 Black ply 35, the full-support scalar
means prefer c8d7 to c8e6, but 23 of 103 worlds prefer the reverse (78 prefer
c8d7; two tie). At 1652104 Black ply 45, 55 of 177 worlds reverse the ordering of
d5f5 and g7b2. Spreading roots across competing move preferences can reduce
which plausible situation a small sample accidentally neglects. Neither example
establishes the best real-game move.

The slightly worse case, 1653110 Black ply 93, has nearly tied means: f5f3 scores
0.687378 versus a6a5 at 0.687218. The sample can switch between them, but the
surrogate cost is tiny. It remains in the aggregate and failed-case record.

All 188 pinned files, table hashes, process exits and memory records passed the
completion audit. Peak measured RSS was 500,350,976 bytes. No forfeits or game
points are applicable because this was not a strength study.

## Next action and concurrent cohort

The historical V1 plan was to keep this implementation isolated and run
a Linux preflight covering default-off parity, partial-score deadline recovery,
private-snapshot integrity, actual overhead and full wire/clock safety. New game
seeds and a complete balanced screen were required. That V1 preflight is now
withdrawn; the V2 correctness gate does not yet replace it. Do not infer a stronger bot
from the diagnostic or combine it with a screen winner without a new protocol.

At 01:29:34 UTC November 4, the existing `sketch5-misty-early-guard-screens-v1`
worker/PID 1500034 was still live. All 24 safety games had passed; the early-only
arm had one clean strength win (1/1), with shield and captor at 0 completed
strength games. That first game had 44 searched decisions, 44 complete risk
tables and no emergency decisions. It is far too early to assess strength.
The worker owns the remote source lock, so no new source or sampler job was
uploaded. Finish its existing screens without modifying or duplicating them.

## Follow-up: real partial scoring and wire safety

The unchanged candidate passed a separate six-process safety study:
[protocol](../benchmarks/plans/macos-misty-balanced-roots-safety-2026-11-03-v1.json),
output `results/macos-misty-balanced-roots-safety-2026-11-03-v1`.
Both injected interruptions occurred after four real scoring calls with
Stockfish cache misses. One explicitly cancelled the proposal; one introduced
a delay so the actual proposal-deadline check fired. Both retained the original
32 uniform roots and private snapshot, completed eight search iterations, and
returned legal guarded moves inside the original turn allowance. No evaluator
fallback or restart occurred. A warmed cache is allowed, so policy equality
after discarded scoring work was deliberately not asserted.

Four capped private-wire games completed 129 plies with no forfeits or
startup/clock/private-history/mandatory-guard errors. They are safety games,
not strength estimates. The candidate made 63 sampler calls:

| Condition | Applied | Other outcomes |
| --- | ---: | --- |
| Short clock, candidate Black | 0 | 9 small supports, 7 search-reserve skips |
| Short clock, candidate White | 0 | 24 small supports, 8 search-reserve skips |
| Normal clock, candidate Black | 2 | 6 small supports |
| Normal clock, candidate White | 0 | 2 small supports, 5 scoring deadlines |

The Black proposals took 95 and 119 ms. White's five eligible turns, at plies
6, 8, 10, 12 and 14, stopped near 140 ms. Reserving 110 ms for a possible UCI
operation means the 250 ms allowance refuses another call after about 140 ms.
Their retained supports ranged from 989 to 100,001 boards, although the proposal
itself remained capped at 256. This is an observed operating-cost limitation
that the eight smaller-support diagnostic histories did not reveal. Do not
interpret passing safety as evidence the sampler activates often or improves
strength. No cap, pilot size, reserve, or candidate setting was tuned afterward.

A separate [Linux preflight](../benchmarks/plans/sketch5-misty-balanced-roots-preflight-2026-11-03-v1.json)
was registered but **never dispatched and is now withdrawn**. Its 19 processes required the current
cohort to complete and release ownership first. It checks native/controller
parity, real partial-score cancellation, 32 timed private proposals and four
fresh-seed private-wire games under the existing pinned Linux resources.
The eight reused histories are explicitly platform replication, not another
opportunity to select on surrogate scores. It cannot launch strength games.

The prepared gate and telemetry checks passed five local read-only processes:
[harness protocol](../benchmarks/plans/macos-misty-balanced-roots-harness-2026-11-03-v1.json).
They rejected ten synthetic aggregate corruptions plus twelve corruptions of
the two applied wire decisions (stale identity, nonuniform weights, wrong quota,
duplicate roots and incompatible private observations). Local safety pinned 635
files and peaked at 1.19 GB measured RSS; the harness pinned 665 files. Linux
preflight remains unproven, and no source upload was attempted while its current
worker remained live.
