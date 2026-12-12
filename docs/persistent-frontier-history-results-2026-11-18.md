# Persistent completion on real private histories

The study completed all 48 filters and passed operational and provenance checks,
but failed its coverage and prediction gates. It is not a playing improvement.
No strength games, default changes or uploads follow from this result.

The candidate preserved exact enumeration and one unfinished sampled history
across deadlines and new observations. It spent half its service allowance on
exact enumeration and the remainder completing sampled histories; the control
spent all service time on exact enumeration. Both used the same frozen model,
memory allowance and total time from 24 archived normal-clock games. No model
was fitted. These are development inference cases, not fresh playing matches.

## Registered outcome

| Measure | Exact control | Sampled completion |
|---|---:|---:|
| Current forecasts | 213/216 | 211/216 |
| Supported forecasts | 113/216 | 134/216 |
| Supported late forecasts | 51/120 | 54/120 |
| Fully enumerated queried endpoints | 107 | 96 |
| Hidden-square Brier, all queries | 0.22210 | 0.24516 |
| King-location Brier, all queries | 0.62510 | 0.72597 |
| Geometric king-exposure Brier, all queries | 0.01885 | 0.02781 |
| p95 charged time / allowance | 0.996 | 0.943 |
| Maximum charged time / allowance | 1.460 | 0.972 |
| Maximum measured memory | 1488.7 MiB | 901.7 MiB |

Recorded frozen-v5 roots scored 0.21533, 0.71702 and 0.00630 on the three
prediction measures. Lower is better. Missing forecasts receive the prospectively
declared penalties of 2, 2 and 1, so unavailable forecasts remain in the result.
The paired 95% interval for native-minus-candidate hidden-square Brier is
[-0.10206, 0.03009]; it does not establish improvement.

Supported means unresolved exact mass bound at most 0.10, or sampled effective
sample size (ESS) at least 8. It is a diagnostic criterion, not an accuracy
guarantee. Candidate support was 62.0%, below 75%; late support was 45%, below
50%. Its 21/216 coverage gain was 9.72 percentage points, below the declared
10-point requirement. The prediction gate failed independently. These thresholds
are not changed after seeing results.

All 24 streams contributed supported comparisons. The audit covered 206 positive
geometric hazards across 18 games, 233 independent Python path checks, 370 input
and source pins, and 776 sealed files. The native sampler binary is byte-identical
to the qualified mechanics build. There were no process, memory, provenance or
clock-gate failures. This is not a claim that every individual exact-control
turn stayed inside its nominal allowance: its maximum ratio was 1.460, under
the registered diagnostic limit of 1.50, which is too loose for a playing deadline.

## What failed in concrete histories

Four of the five missing candidate forecasts occur in the black seat of
`rerank-population-frozen-729117201-white`, at plies 49, 57, 65 and 73. Each
query attempted roughly 3,200 completions and found no surviving current sample.
At ply 73 most unresolved mass was still at depths 23–26. The deepest tiny
remaining branches were at depth 42. This is a backlog of old hypotheses, not
a deadline deleting the ledger or an assertion that the true position is
logically impossible. The fifth missing forecast was white at ply 56 in
`rerank-population-frozen-729117209-black`, with 1,787 zero-weight trials.

The same white stream at ply 40 shows the other failure: one of 1,669 sampled
completions survived. Its single resulting placement gave hidden-square Brier
0.6667 and king-location Brier 2.0, versus native roots' 0.2632 and 0.9688.
It was correctly labelled unsupported (ESS 1). A current compatible board is
not enough to justify a confident probability distribution.

Conditional analysis helps separate missing coverage from poor forecasts, but
does not replace the full-cohort result:

| Matched subset | Queries | Native hidden Brier | Exact | Sampled |
|---|---:|---:|---:|---:|
| Both experimental forecasts current | 211 | 0.21723 | 0.19832 | 0.20358 |
| Candidate supported | 134 | 0.23718 | 0.17773 | 0.17081 |
| Candidate actually uses sample readout | 60 | 0.30721 | 0.26789 | 0.27603 |
| Late queries with current candidate | 115 | 0.14986 | 0.18716 | 0.19275 |

Thus the failure is not solely the missing-forecast penalty. The difficult late
subset is worse even when a candidate forecast exists. Splitting enumeration
time also reduced fully completed endpoints from 107 to 96. A counterfactual
that substitutes already-recorded native predictions on missing queries looks
better, but has not paid for generating those predictions; it is not a qualified
fallback controller or a passed gate.

## Precisely what survived deadlines

Across all turns the candidate produced 604,340 positive and 1,129,195 zero-weight
trials. Query archives contain 99 trials whose source endpoint predates their
target endpoint, across 21 streams; seven were positive. These demonstrate
continuation through new observations. The original review's
`resumedAcrossObservationsGames = 4` counts only explicit extension from already
completed/ready phases, not every continuation of an active path. A separate
read-only retention audit records this distinction without changing the original
review. Nonquery paths were not archived, so the 99 is a lower bound for the run.

The controller preserves pending exact alternatives, the private ledger and one
in-flight sampled path. It does **not** carry a bank of completed sampled boards
into the next turn. `control.update` creates a new accumulator each turn; its
published samples are archived for that endpoint but not used as next-turn
particles. Carrying those completed hypotheses is the next architectural
question, not a capability this result has already demonstrated.

The candidate also still samples starting points in proportion to unresolved
prefix mass. A large amount of old mass can dominate that choice even though
almost none of its paths survive the later observations. Retaining work avoids
recomputation, but does not by itself solve rare-survival sampling.

## Next bounded hypothesis

Test a persistent bank of completed weighted histories, advancing them through
new private evidence before spending time completing more old prefixes. Keep
the exact unresolved frontier as an independent recovery source. Do not insert
stale boards as current or add approximate sample weight to exact mass.

Each carried history must retain board, repetition/context state, endpoint,
proposal provenance and weight. An interrupted successor scan retains its
cursor and partially accumulated probability. Completed successors can become
available immediately; unfinished parents stay explicitly pending. New samples
from the older frontier can replenish diversity. Their weights need an explicit
accounting rule across source batches; raw sums from batches of different sizes
must not be blindly combined, and failed draws must remain in normalizers.

Qualification must first prove this accounting on independently enumerated
small cases, including interruption, new observations, memory backpressure,
duplicate paths, zero-weight paths and different batch sizes. Subsequent real
histories must be new to this series, with all maintenance and readout charged
to the same allowance. Report distinct histories and ancestry as well as ESS;
copying one particle does not create new information. This is a design direction
only: no successor implementation, protocol, seeds or job is registered yet.

## Evidence and ownership

- Protocol: `benchmarks/plans/sketch5-persistent-bridge-histories-2026-11-18-v2.json`.
- Remote sealed audit: `results/sketch5-persistent-bridge-histories-2026-11-18-v2/review.json`.
- Local pin/arithmetic audit: `results/local-persistent-history-review-2026-11-18-v2.json`.
- Matched subsets and concrete queries: `results/local-persistent-history-analysis-2026-11-18-v2.json`.
- Retention clarification: `results/local-persistent-history-retention-audit-2026-11-18-v2.json`.
- V1 input-dispatch failure: `results/local-persistent-history-dispatch-failure-2026-11-18-v1.json`.

Supervisor 1178581 completed at 00:16:06 UTC on November 18 and was verified
absent again at 00:22:14 UTC. V1 never reached preflight or filters because a
historical audit existed only locally; V2 supplied those same bytes explicitly,
with fresh diagnostic seeds and the original unplayed roster. Both records
are preserved. Frozen v5 remains the submission checkpoint; automations remain
paused and the top-five goal remains unachieved.
