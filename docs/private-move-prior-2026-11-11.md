# Private move prediction as a component for Misty

Both fixed training seeds passed held-out prediction and a separate independent
audit. CPU latency and belief-update transfer remain unqualified. This study trains a small
opponent-action predictor; it does not replace Misty, train a value head, run
search during fitting or create a playing checkpoint. A failed end-to-end RL
screen motivates keeping Misty as the main track while testing narrower learned
components separately.

## Frozen hypothesis and data

The question is whether learned action probabilities improve both capture and
quiet-move prediction relative to uniform legal actions and our fixed native
visible-board prior. The earlier fixed prior's quiet-move regression is preserved;
aggregate prediction gain alone is insufficient.

The frozen corpus contains 184 complete Linux games, 17,238 decisions and 92
connected groups from three historical families. Both roles, colors, variants
sharing a seed and duplicate transcripts stay together. Splits are 104 training,
20 validation, 20 grouped-test and 40 opponent-family-test games. Decision counts
are 10,055 / 1,862 / 2,070 / 3,251. Current issue-cohort and sampler games are
excluded. Outcomes do not select training examples.

Inputs contain only current private pieces, visibility, known own castling
rights and legal actions. The model has two 32-channel convolutions and a shared
action-scoring head; 20% uniform probability preserves full support. It has no
recurrent hidden history, opponent identity, hidden-board input or outcome input.
Referee boards are opened afterward only to audit private exports.

## Qualification and the preserved exporter failure

Linux runtime, privacy and fitting contracts passed. A synthetic end-to-end
exercise completed twenty optimizer steps across the two fixed seeds, saved
every epoch checkpoint and reloaded them before evaluation. This established
pipeline operation, not chess prediction. A separate NumPy-only scorer rebuilt
labels, metrics and grouped intervals; it rejected five deliberately corrupted
evidence sets. The local fitting-boundary contracts also passed.

The first authentic export stopped before writing its first game. A visible-only
FEN cannot recreate an observation mask: a hidden piece immediately ahead of a
pawn can block its push without becoming visible. Removing that piece creates a
phantom legal push. In the first failed private stream, a4-a5 and b2-b4 appeared
in the reconstructed native action set although their destinations were unseen.
This was an exporter/baseline-input bug, not a newly demonstrated arena-bot bug.

V2 adds an explicit observation/legal-action adapter around the unchanged native
scoring formula. It verifies that the FEN contains only the supplied visible
pieces and that masked native moves equal the supplied legal actions. Six
synthetic blocked-pawn cases cover both colors and three different hidden piece
types; distributions match the original full-world native baseline exactly.
The same frozen 184 games then passed all sixteen contracts and an independent
array/split audit. No games were dropped, no split changed, and no historical
model was fitted before this repair. V1's failure and private-only diagnosis
remain preserved.

## Registered historical fit

Protocol: `benchmarks/plans/sketch5-private-move-prior-fit-2026-11-11-v1.json`
SHA256 `c8a18e0fc97a5a42cf4fb093adb7bb489cf3aa81358a97f87b3bcb33a8f41cfb`.
Job/output: `sketch5-private-move-prior-fit-2026-11-11-v1` /
`results/sketch5-private-move-prior-fit-2026-11-11-v1`.
Dispatched 16:00:31 UTC, PID 1883086. Linux export and the independent 184-game
audit passed. Both fits completed before held-out evaluation began at 16:04:23
UTC. Both selected epoch 9 using validation alone. The original study stopped
at 16:07:47 UTC because its final independent reader repeatedly decompressed
whole prediction arrays and exceeded the registered 180-second audit limit.
That failed job and its unchanged checkpoints and predictions remain preserved.

A separately registered cached reader loaded each array once, with unchanged
scoring mathematics and the same 180-second limit. It rejected all five evidence
corruptions and independently checked every saved prediction in 8.06 seconds.
The separate review completed at 16:10:26 UTC; it did not refit the models or
rerun held-out inference.

## Completed prediction results

The test includes 60 games, 5,321 decisions and 30 connected groups. All required
quiet/capture, split, split-by-capture and source-family checks passed for both
seeds. Scores weight games equally. Intervals are paired group-bootstrap
intervals for absolute log-loss improvement in nats, not game-win intervals.

| Training seed | Log loss | Improvement over uniform | Improvement over native prior | Native-prior gain, paired 95% interval |
| --- | ---: | ---: | ---: | --- |
| 83910001 | 2.57813 | 23.06% | 14.84% | 0.44928 [0.40584, 0.49702] |
| 83910002 | 2.57934 | 23.02% | 14.80% | 0.44807 [0.39927, 0.50063] |

Exact top-1 accuracy is about 29.4% for both models. Capture-conditional
calibration error remains about 0.22. This supports testing soft weights with
retained uniform support, not discarding alternative boards or claiming strong
play. Weighting cannot recover a true board already missing from the belief.

Independent evidence:
`results/sketch5-private-move-prior-cached-review-2026-11-11-v1/review/historical-review.json`,
SHA256 `3cd659bcd4a64b72e77fe38d33aac558f0083f5bfbf9ef4b665a491badaab5e2`.
The original fitted-study failure remains a failure; the new review is a
separate successful audit. No playing checkpoint, strength result or default
change follows from this prediction result.

## Fixed fitting and advancement rules

Linux rebuilds and independently audits the private export, then fits seeds
83910001 and 83910002 from fresh weights for ten epochs each. Adam uses learning
rate 0.001, batch 128 and gradient cap 1.0, with equal game weighting. Earliest
best validation-only epoch selects each checkpoint. Both seeds must finish
before either held-out test set receives learned predictions. All checkpoints,
receipts, probabilities and an independent final score audit are retained.

Resource bounds: one Torch/BLAS thread on the existing two-core/four-thread lane,
8 GiB address space, 6 GiB RSS, nice 10, no GPU, source and compute locks. The
shared fitting allowance is one hour. This is fixed-work training, not a timed
strength or latency comparison; it does not relax the outstanding game cohort's
host-admission limits. No retry or budget extension follows a failure.

Both seeds must exceed both baselines by at least 5% relative held-out log loss,
with a paired group-bootstrap 95% lower gain above zero. Quiet, capture, both
held-out splits, their intersections and source families must not regress.
A prediction pass still requires a separately registered CPU latency check
(256 views, p95 <= 50 ms) and untouched-history observation prediction before
Misty integration. No automatic games, default change, upload or promotion.

Key evidence:

- `results/local-private-move-prior-qualification-2026-11-11-v1/export/failure.json`
- `results/private-move-prior-export-failure-audit-2026-11-11-v1.json`
- `results/local-private-move-prior-qualification-2026-11-11-v2/gate.json`
- `results/local-private-move-prior-fit-contracts-2026-11-11-v1/gate.json`
- `results/sketch5-private-move-prior-linux-preflight-2026-11-11-v1/gate.json`
- `results/sketch5-private-move-prior-independent-review-2026-11-11-v1/gate.json`
- `results/sketch5-private-move-prior-fit-2026-11-11-v1/evaluate/predictions/result.json`
- `results/sketch5-private-move-prior-cached-review-2026-11-11-v1/gate.json`

## Next registered CPU check (not yet dispatched)

Protocol: `benchmarks/plans/sketch5-private-move-prior-latency-2026-11-11-v1.json`,
SHA256 `ad91bc188c740abcd2767a65dc60d6fcd411c8818dbd918f7f1401346b2c834f`.
Both selected epoch-9 checkpoints remain frozen. The benchmark uses four fixed
batches of 256 distinct validation-only private views, 1,024 views total, sampled
with seed 84010001. Each model receives exactly four warmups and 40 measured
batches on one Torch thread, with unchanged Linux affinity and memory limits.

The 50 ms p95 limit includes encoding, legal-UCI conversion, batch/tensor
allocation, CPU inference, output conversion and probability validation.
History loading, model startup and disk archival are separate. Generating an
opponent's observation/legal moves from a candidate board is also excluded here;
later end-to-end belief-update measurements must include that additional cost.
Both models must pass; there is no best-seed selection. All distributions and
wall-time samples are retained for a separate reader. CPU time is diagnostic
only and cannot substitute for the wall-time gate.

Local synthetic checks rejected six invalid evidence/distribution cases and a
slow second seed. All 1,024 fixture views reconstructed from 40 private files;
there were no model calls or timing claims in this local check. Linux timing has
not launched: the 16:16 UTC read-only sample showed load 442.9 on 256 logical
CPUs and CPU pressure 29.76%, above the preserved admission limits (192 and 10%).
The runner requires qualified host conditions before and after measurement.
No clock threshold, prior failure or remaining strength-game schedule changed.

Only a clean latency pass permits the next separately registered observation
forecast study. That study must compare complete predicted observation
distributions, distinguish missing support from bad weights, and use private
histories outside fitting and model selection. It must not reinterpret an
unsupported forecast as confidence or insert invented boards into the belief.

## Observation forecast implementation and synthetic evidence

The isolated forecast component is now implemented in
`research/move_prior/forecast.py`, with its final publication guard in
`research/move_prior/forecast_v2.py`. A query contains a supplied sample of at
most 256 compatible hypothetical worlds and the player's current private
endpoint. For each world it derives only the opponent's current private pieces,
visibility, own rights and available actions before calling a policy provider.
The provider receives neither the actual world nor the future observation.

All providers use the same parent support. Their probabilities are propagated
through every hypothetical legal reply and aggregated by our resulting
observation. Distinct-state and uniform-action controls remain separate; paths
that transpose to the same successor accumulate rather than silently losing
their probability. A fixed 1% OTHER bucket records unrepresented observations.
An empty or late forecast is explicitly unsupported and receives no artificial
perfect score. Supported conditioning retains the previous advisory's 50%
uniform state mass. It does not mutate, enlarge or prune Misty's belief.

The first synthetic preflight passed 19 checks. A subsequent source review
found that its last deadline check preceded final probability aggregation.
A deterministic regression reproduces publishing after that phase consumes the
budget. The separate V2 guard rejects such publication without changing an
ordinary complete forecast. V1 and its scope remain preserved; V2 passed all
22 checks. The tests include native private
action parity, hidden-pawn blockers, both colors, castling, promotion, en passant,
terminal outcomes, transpositions, stale endpoints and deadline rejection.
No trained model, historical transcript or playing bot was used in these checks.

- V1 protocol: `benchmarks/plans/local-private-move-prior-forecast-contracts-2026-11-11-v1.json`
- V2 protocol: `benchmarks/plans/local-private-move-prior-forecast-contracts-2026-11-11-v2.json`
- V2 evidence: `results/local-private-move-prior-forecast-contracts-2026-11-11-v2/gate.json`
- Reproduced deadline gap: `results/local-private-move-prior-forecast-contracts-2026-11-11-v2/contracts/aggregation-deadline.json`

## Separate hypothesis: adapt trust in the priors from observed outcomes

The model learned from our historical bots. A uniform or unusual opponent may
therefore be poorly described by it. A separate, opt-in `ObservationMixture` in
`research/move_prior/mixture.py` combines four observation forecasters: uniform
distinct states, uniform legal actions, the fixed native heuristic and one
frozen learned model. Each starts with weight 1/4. No coefficients are fitted.
After observing the opponent's effects, an expert's weight is multiplied by
the probability it assigned to that observation and renormalized in log space.
No actual opponent move is needed. The two neural training seeds would be
evaluated separately, not combined or selected by test score.

For any common sequence of supported observation buckets, this update obeys

`L_mixture = -log(sum_j exp(-L_j) / 4) <= min_j L_j + log(4)`.

This is a prediction-loss identity against the best **fixed** forecaster on the
same queried sequence. It is not a win-rate, true-world coverage, calibration,
changing-opponent regret or cumulative state-posterior guarantee. Missing support
receives no forecast or model update; a shared OTHER observation gives every
expert the same evidence. Current state weights still have the 50% uniform floor
and do not introduce boards absent from the common sample.

A preregistered synthetic check passed eleven contracts over four 160-step
sequences (seed 84020001), including a changing source. At every step the online
loss matched an independently calculated whole-sequence mixture likelihood.
Invalid, stale, duplicate and caller-mutated evidence was handled without
corrupting the update. These are 640 synthetic prediction rounds, not chess
games. There were zero learned-model calls and zero historical inputs.

- Protocol: `benchmarks/plans/local-private-move-prior-expert-mixture-contracts-2026-11-11-v1.json`
- Evidence: `results/local-private-move-prior-expert-mixture-contracts-2026-11-11-v1/gate.json`

The single-model CPU latency protocol remains unchanged. Passing it is necessary
before prospective learned observation forecasts; the full forecaster and
mixture must later be measured end to end, including candidate observation
generation, transitions, copying and aggregation. Neither new component is
integrated into an arena or default bot, and no historical efficacy claim follows
from these synthetic contracts.

## First fresh private-belief collection (November 11, 16:52–16:53 UTC)

To acquire actual game inputs while Linux timing remains unavailable, a separate
Mac collection ran with the frozen combined-correctness/Idle Budget
parent. It plays six fresh capped diagnostic games: Misty, uniform legal moves
and capture-first, each in both colors. All use 180+2 clocks and a 128-ply cap.
Misty has eight fixed search iterations, its existing clock-dependent deadline,
262,144 belief capacity and 32 search roots. These are diagnostic trajectories,
not a new strength screen or a continuation of the Linux cohort.

At white plies 8,16,...120 and black plies 9,17,...121, the collector saves up to
256 distinct current worlds after the move has been chosen. A separate RNG is
derived from the seed and private endpoint. Native progress, snapshot and search
RNG must remain unchanged; empty samples are recorded too. Sampling and output
remain charged to the clock, so unchanged fixed-work decisions do not establish
whole-game timing parity. No model is loaded, fitted or consulted by either bot.

Two fresh seeds each passed parent/off/on parity before games: all six processes
agreed on move, policy, roots, search RNG, snapshot, risks and values. Repeated
passive samples were identical and did not mutate native state. The collection
requires clean clocks/protocol/provenance, zero forfeits, at least 24 delivered
next-observation targets and at least four per opponent style. Failures stop the
study without replacement games. First game started at 16:52:47 UTC.

The private export keeps own observations only through the own-move result, own
move and retained worlds in query files. Subsequent private observation targets
are separate. Referee boards are used only after play for integrity checks. A
later forecast worker must seal predictions before opening targets, following
the unchanged Linux CPU latency prerequisite. No learned efficacy is measured
by this collection and no automatic follow-up is dispatched.

Protocol: `benchmarks/plans/local-private-move-prior-collection-2026-11-11-v1.json`
(SHA256 `f392268308fdd0a56aa8f1bfdb5db7db2b6791ad2a3a52cf1d6c1568fc94c398`,
203 pinned inputs). Output: `results/local-private-move-prior-collection-2026-11-11-v1`.

The 16:44:49 UTC Sketch5 sample still showed load 444.2, CPU pressure 27.25% and
full memory pressure 1.80%, with no live registered research workers. Timed Linux
checks and the 34-game continuation remain undispatched, not silently rerun.

## Collection result and separately registered cadence repair

V1 finished all six games with clean audits and zero forfeits, but failed its
per-style availability rule: 42 next-observation targets against Misty, one
against random legal moves and three against capture-first. The weak opponents
lost after 8/17 and 10/33 plies, before many scheduled snapshots. This is a
collection-design failure, not a model loss or a reason to exclude those games.
V1 is preserved and no forecasting followed it.

V2 changed only the passive recording cadence to every decision from move one.
It retained six games, the same bots, eight fixed search iterations, 180+2 clocks,
128-ply cap and validation thresholds, with fresh parity/game seeds
84200001–84200002 / 84210001–84210003. Protocol SHA256 is
`c47a5228b9e26a74872478652d6d0a07174d2da453e2c7e67fd7bbb2ea955fdf`.
Six parity processes passed and all six games completed at 16:57:13 UTC, with
zero forfeits and zero Misty emergency decisions. The games produced 197
snapshots and 189 delivered next-observation targets: 150 against Misty,
20 against uniform play and 19 against capture-first. Eight ending queries
are censored; they are retained explicitly. These games used no learned model
and are not a playing-strength comparison. No prior result was pooled or replaced.

An independently registered reader checked every exported prefix against the
private wire, exact own moves, target separation, every snapshot and pinned
record. It rejected six corruptions: future observation, foreign field, wrong
own move, wrong target, stale endpoint and omitted query. All checks passed.

A post-decision audit found the real piece arrangement absent in 39 of 197
256-world samples, all from Misty games. Thirty-eight had only a subset of the
full belief, so they do not establish complete belief loss. One final black
decision at ply 35 of `game-84210001-white` had only four retained worlds, all
sampled, none containing the true arrangement. Earlier updates reached the cap
and dropped pending continuations (735,474 cumulatively by ply 29). The belief
was nonempty throughout; no fallback occurred. Thus nonempty does not imply
that retained support is correct, and likelihood weights cannot restore a
missing world. This observation does not identify the exact operation or ply
where truth was lost.

The final position must not be used as evidence that belief loss caused the
defeat: the actual full board also had no immediately safe move among its
41 legal choices. The recorded guard likewise marked all four hypothetical
worlds losing for every move. The six preceding black choices are preserved
for context; earlier decisions require separate analysis. Exact full-FEN truth
was missing in 59 snapshots, versus 39 for placement/repetition-position
equivalence; these measures are deliberately reported separately.

Evidence:

- `benchmarks/plans/local-private-move-prior-collection-2026-11-11-v2.json`
- `results/local-private-move-prior-collection-2026-11-11-v1/gate.json` (failed availability)
- `results/local-private-move-prior-collection-2026-11-11-v2/gate.json`
- `results/private-move-prior-collection-review-2026-11-11-v2.json`
- `results/private-move-prior-collection-loss-context-2026-11-11-v2.json`

Next remains the unchanged CPU latency gate, followed by a separately registered
sealed forecast evaluation on all V2 queries. The 16:57 UTC host snapshot still
failed admission (load 430.4, CPU pressure 25.77%, memory full pressure 2.01%).
There are no live registered Linux jobs and no latency or learned-playing claim.


## November 11, 17:25 UTC: Mac portability failed; separate untrained mixture passed

The unchanged Linux models received a separately registered Mac portability and
latency check. V1 aborted its first forward call because the harness omitted the
uint8-to-float32 conversion used by the original inference path. It produced no
predictions or timings. V2 preserved that failure, repaired only the conversion,
and used held-out portability inputs 128–255 plus a fresh validation-fixture
shuffle. Its maximum absolute probability differences from saved Linux results
were 8.64e-7 and 1.1921e-6 for the two models. The latter exceeds the registered
1e-6 tolerance. V2 therefore failed before latency measurement. No tolerance
was relaxed, no trained-model forecasts launched, and no weights changed. The
small difference is consistent with floating-point arithmetic variation, but
its precise cause was not isolated by this check. Linux qualification remains
separate and pending.

A different, untrained hypothesis was then registered: update weights among
uniform distinct successor states, uniform legal transitions, and the existing
native heuristic using only newly received private observations. Three experts
start with equal weights; there is no fitting, forgetting, neural model, pruning
or playing-bot change. This does not bypass either neural qualification gate.
All 197 V2 collection queries were forecast before the scoring process opened
any target observations. Eight ending queries remained censored.

All 189 delivered targets had complete forecasts and were represented in the
sampled successor observations. Each conditional state advisory retains a 50%
uniform component. The independently audited descriptive results are:

| Predictor | Equal-style/equal-game log loss | Brier score |
| --- | ---: | ---: |
| Uniform distinct states | 2.32349 | 0.84338 |
| Uniform legal transitions | 2.34359 | 0.84857 |
| Fixed native policy | 2.12241 | 0.79051 |
| Observation-updated three-expert mixture | 2.17122 | 0.81612 |

The mixture improved log loss 6.55% over distinct states; the fixed native
policy improved 8.65%. Against random-legal play the mixture was slightly worse
than distinct states (2.18494 vs 2.17672), within the registered 0.05-nat margin.
The complete forecast plus conservative mixture-update accounting had p95
0.8566 seconds and maximum 1.2258 seconds. All registered diagnostic gates
passed. An independent reader verified all 197 records, state-to-observation
mass aggregation, chronological expert updates and the log(3) prediction bound;
it rejected four corrupted records and found zero late publications.

These are only six capped fixed-work games and three seed/color groups, so no
statistical generalization or playing-strength conclusion follows. The mixed
model did not beat the fixed heuristic. It must not be called a stronger bot.

A separately recorded post-result description shows why improved prediction
alone is insufficient. Of 189 conditionals, 98 have at most 32 states, including
22 with only one. Median total-variation distance from uniform is only 0.03668;
median effective sample fraction is 0.98956. Only 26 cases both have more than
32 states and variation at least 0.1. The three largest observation-score gains
had only 31, 2 and 4 remaining states and almost uniform conditional weights.
Predicting an obvious capture can improve observation scores substantially
without materially resolving which compatible board is real. All observations
being represented also does not undo the previously audited missing true boards.

Therefore this result does not yet justify spending about one second per turn
on live forecasting. The next design compares actual fixed-work search decisions
under uniform versus mixture proposals on every eligible large-support context,
not only the 26 cases with conspicuous reweighting. The current playing bot,
frozen sources, and paused automations are unchanged.

Evidence:

- `benchmarks/plans/local-private-move-prior-latency-2026-11-11-v1.json` (harness failure)
- `benchmarks/plans/local-private-move-prior-latency-2026-11-11-v2.json` (parity failure)
- `results/local-private-move-prior-latency-2026-11-11-v2/portability/result.json`
- `benchmarks/plans/local-native-observation-mixture-2026-11-11-v1.json`
- `results/local-native-observation-mixture-2026-11-11-v1/gate.json`
- `results/native-observation-mixture-review-2026-11-11-v1.json`
- `results/native-observation-advisory-description-2026-11-11-v1.json`

Sketch5 was reachable at 17:24:53 UTC, but load 432.94 still exceeded the frozen
192 admission limit; no registered jobs were live. Neither the remaining 34
Misty games nor Linux neural latency was dispatched or duplicated.


## November 11, 17:43 UTC: actual search impact failed its gate

The isolated prepared-root study completed all **364 searches**: every one of
the 91 conditional supports larger than 32 worlds, two root/search seeds, and
uniform versus weighted proposals. Both arms used the same possible boards,
16 identical uniformly sampled roots and 32 total distinct roots. The remaining
16 draws used coupled randomness. The frozen corrected Misty controller,
Stockfish and 32-iteration search budget were unchanged. These were deliberately
Mac diagnostics, not full games or Linux results.

Uniform-prior parity and forced-interruption completed-policy retention passed
before the comparisons. Every search completed all 32 iterations with zero
evaluator fallbacks, restarts, illegal actions or deadline failures. The
independent review passed all private-prefix, compatible-board, root, policy and
source checks and rejected five deliberately corrupted records.

The mechanism gate **failed**: only **1/91 positions** changed the committed
action in both replicates, versus 10 required. Across individual replicates,
only **9/182 comparisons** changed moves. Search itself averaged 0.435 seconds;
the maximum was 1.874 seconds. Forecasting cost is separate and was not charged
to these prepared searches. This does not justify paying the forecast's roughly
0.857-second p95 cost in live play. No playing bot was modified or promoted, and
no strength games follow this failed gate.

Post-decision referee inspection found no immediate king exposure in either
arm. The real piece placement was absent from **24/91 prepared supports**;
these descend from sampled roots, so this is not proof that the full main
belief was empty. At the only consistently changed position, Black at ply 71
in `game-84210001-black`, weighting chose `Qe6-f5` in both replicas; uniform
chose `a6-a5` or `h4-h3`. None captured material or exposed the king immediately;
the one-ply audit supplies no evidence that the queen move was better.

Evidence:

- [Frozen protocol](../benchmarks/plans/local-native-observation-search-impact-2026-11-11-v1.json)
- [Complete gate and per-case results](../results/local-native-observation-search-impact-2026-11-11-v1/gate.json)
- [Independent review](../results/native-observation-search-impact-review-2026-11-11-v1.json)
- [Post-choice tactical descriptions](../results/native-observation-search-tactics-2026-11-11-v1.json)

The distinct next hypothesis is **persistent trajectory likelihood**, as opposed
to resetting the incoming board distribution to uniform each turn. A
[design-only record](../benchmarks/plans/persistent-native-history-prior-design-2026-11-11-v1.json)
specifies shared support, transposition mass accounting, bounded work, explicit
unavailability and fresh prospective validation. It is not registered or
implemented, and has no result. It must not be described as recovering missing
boards. Existing Linux strength work has priority when host admission permits.


## Persistent trajectory likelihood: fresh diagnostic failed

The standalone cumulative-history kernel is now implemented. Its first synthetic
version incorrectly treated actual king capture as the terminal rule; the oracle
rejected it. V2 matches the qualified referee's King capturable rule and passed
its synthetic checks. This was an error in the new kernel and our interpretation,
not evidence of a bug in the old native terminal filter. V1 remains preserved.

Six fresh unchanged-bot collection games produced 256 decisions and 248 next
observations. An independent audit passed, including all private-history exports
and six corruption rejections. The cumulative forecast test also includes four
initial White moves from Black's perspective, giving **252 delivered targets**.

The predeclared gate failed: only **177/252 (70.2%)** forecasts remained available
versus 95% required. Three streams exceeded their one-second total component
budget at 4,096 retained boards (plies 36, 33 and 22); the protocol then marked
those streams unavailable instead of resetting them. Across available forecasts,
equal-style/equal-game/equal-side log loss was 1.873824 for cumulative likelihood
and 1.879226 for one-step likelihood: **0.287% improvement**, below 5%. Brier
improved slightly; p95 component time was 0.467381 seconds and maximum time
1.004817 seconds. Cheap subsequent unavailable records are included in the timing
distribution, so that p95 does not establish reliable sustained operation.

An independent chronological audit verified all 252 receipt/observation pairs,
private-prefix digests, probability normalization, score calculations, grouped
metrics and permanent-failure accounting. It confirmed the failed gate. This
hypothesis does not advance to search integration or strength games. It does not
refute the separately trained move predictor, which is still awaiting Linux
latency qualification.

Evidence: [forecast protocol](../benchmarks/plans/local-private-history-forecast-2026-11-11-v1.json),
[complete result](../results/local-private-history-forecast-2026-11-11-v1/gate.json),
[independent audit](../results/private-history-forecast-review-2026-11-11-v1.json).

The user has now explicitly authorized parallel Sketch5 games and throughput
experiments without historical host-pressure admission blocking. A separate
[latency resource amendment](../benchmarks/plans/sketch5-private-move-prior-latency-2026-11-11-v2.json)
retains the frozen models, 40 batches per seed, one CPU inference thread, 50ms p95
limit and all input/score checks; host pressure is recorded rather than gated.
Neither learned model has been integrated into a playing bot.


## Linux latency result under the new compute policy — 18:25 UTC

The V2 CPU latency job completed and its saved-output reviewer checked all
20,480 predicted distributions. Both unchanged models missed the unchanged
50 ms p95 budget for a batch of 256 private views:

| Frozen seed | Median | p95 | Maximum |
| --- | --- | --- | --- |
| 83910001 | 129.30 ms | 164.28 ms | 188.59 ms |
| 83910002 | 111.30 ms | 139.61 ms | 144.82 ms |

Measurement includes encoding, packing, CPU inference and probability checks,
not model loading or board enumeration. One Torch/BLAS thread was used within
the assigned four logical CPUs; GPUs were deliberately unused for this CPU
inference question. Shared-host pressure was recorded, not gated, so these
numbers are not an isolated-machine benchmark or an arena speed claim.
All source/model pins and the fixed runtime environment were checked. The job
completed normally with a **failed latency gate**, not a process failure.
No dependent observation-transfer study or playing-bot integration launched.
The previously audited prediction improvement remains; speed and strength are
separate requirements. Acceleration would be a new registered implementation
comparison, with unchanged model outputs checked and fresh timing batches.

Evidence: [V2 gate](../results/sketch5-private-move-prior-latency-2026-11-11-v2/gate.json),
[protocol](../benchmarks/plans/sketch5-private-move-prior-latency-2026-11-11-v2.json).
