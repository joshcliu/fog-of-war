# Retaining completed histories: partial benefit, failed qualification

The registered comparison completed all 48 filters on 24 archived private
histories on Sketch5. Integrity, clocks, memory, mechanism and representation
checks passed; useful coverage and aggregate prediction gates failed. This is
an inference study, not 48 chess games. No playing integration or release change
follows. The unchanged frozen v5 remains the submission checkpoint.

| Measure | Rebuilt samples | Retained histories |
| --- | ---: | ---: |
| Current forecasts on 199 native-live queries | 192 | 193 |
| Supported forecasts on those queries | 122 | 107 |
| Supported late forecasts, 104 queries | 44 | 46 |
| Hidden-piece Brier error, all native-live queries | 0.27923 | 0.26077 |
| King-location Brier error | 0.57201 | 0.56306 |
| Geometric action-risk Brier error | 0.04150 | 0.03670 |
| p95 charged-time / allowance | 0.924 | 0.955 |
| Maximum charged-time / allowance | 0.939 | 1.019 |

Lower prediction error is better. Retention's 6.6% hidden-piece improvement
over rebuilding is descriptive: the paired 95% difference interval is
[-0.00010, 0.03904], including zero. Frozen v5's recorded roots scored 0.23173
hidden-piece error, 0.62331 king error and 0.00634 action-risk error. Missing
forecasts received the declared 2/2/1 penalties. The retained-versus-native
hidden-piece interval is [-0.11666, 0.05418], also inconclusive and in the wrong
mean direction for admission.

The penalty is not the whole explanation. At the 96 late queries where both
experimental arms returned current boards, hidden-piece error was 0.16506 for
v5, 0.22207 for rebuilt and 0.21007 for retained. Retained king error was also
worse on that late subset. On all 192 common-current queries retention was
better in hidden-piece error, 0.20700 versus v5's 0.23747. These conditional
subsets explain the pattern but do not replace the failed aggregate gate.

Retention operated in 20 streams and supplied the selected forecast in 21.
It carried 231,172 trajectories successfully across observations and rejected
262,766. It admitted 276,447 new positive trials and counted 673,782 new
rejections. All original trial denominators and global weights were preserved.
Of 92 unsupported native-live retained queries, 31 had some bank members still
behind the observation, 23 had insufficient effective sample size, 32 relied on
unresolved exact mass and six had no current forecast. A partially caught-up
bank was deliberately never called supported.

## What the actual histories show

**Retention can preserve a useful hypothesis when new draws rarely succeed.**
In release-versus-Auxiliary game 729117305 as Black, ply 41, 44 previous
hypotheses survived and only two fresh draws succeeded among 3,604 attempts.
The resulting 46 current trajectories had ESS 14.15. Hidden-piece error was
0.01848, compared with 0.5 for rebuilt and 0.25129 for the original roots.
The next turn retained 46 trajectories while fresh sampling added only one.
This is useful diagnostic evidence, not a counterfactual game win.

**Saving every completed particle did not prevent population collapse.**
In game 729117306 as Black, only two particles remained at ply 33. Both were
rejected at ply 35, where two new ones appeared; both of those failed at ply 37.
No new positive sample appeared through the inspected ply 53. At ply 49, all
2,208 fresh attempts failed, with 1,665 already failing at private-ledger depth
17. Most source draws still began around depth 16 despite the current endpoint
being 49. The pending exact frontier remained stored. It was not erased by a
deadline, but sampling it repeatedly rarely reached the later observations.

**One current board is not an adequate belief.** In game 729117311 as Black,
ply 57, one carried trajectory survived and 2,454 fresh draws failed. Its ESS
was one, and hidden-piece error was 0.55172 versus v5's 0.25950. That last
particle was rejected on the following turn. Memory and currentness alone do
not resolve confidence or diversity.

## A concrete source of wasted inference

A separate read-only census found repeated complete rejection scans at the same
canonical board, repetition context and private-ledger depth. Across the three
examples above, respectively 71.6%, 35.0% and 61.7% of complete zero-compatible-
move scans revisited a previously rejected state. Partial-menu suffix rejections
were excluded because they do not certify the full state impossible. These are
fractions of rejection records, not fractions of total runtime or promised
speedups.

The frozen model mixes in 5% uniform legal-action probability, so a complete
zero-compatible-move scan can identify a structural contradiction with the
already-observed transcript. Currently the sampled branch dies, but its negative
result does not inform later proposals. The proposed next architectural step is
to share **certified impossible continuations**, with full repetition, rights,
private-ledger and source-suffix semantics. This would preserve completed
negative inference alongside completed positive histories. It must never prune
merely unlikely states or infer a whole parent impossible from one failed child.

Earlier deterministic rules caching and two-step lookahead were already studied;
their speed gains did not establish adequate board coverage. This is a different
question: whether completed contradiction proofs can eliminate repeated failed
proposals while preserving the exact target distribution. No successor protocol,
seeds, implementation or job has been registered yet. Fresh exact-reference and
equal-clock qualification would precede any playing integration.

## Audit and execution

All 1,726 actual-turn updates were charged. Source and carried record arithmetic,
lineage edges and query projections passed review; 1,427 source paths and 852
carried paths were independently replayed through Python rules. All 24 streams
had supported comparisons; there were 209 hazardous legal actions across 20
streams. Maximum measured process usage was about 510 MiB, below the 2 GiB
service threshold, with no memory stops. Thus this run does not support memory
pressure as the explanation for its failures.

V1 failed before importing the runner because dispatch preceded the upload's
terminal acknowledgment. Its failed supervisor and receipt are preserved. V2
kept the code, native binary and unused history roster unchanged, used fresh
diagnostic/sampling seeds and launched only after a successful verified upload.
V2 supervisor 2083185 completed at 04:55:55 UTC, exit zero, and was verified
absent before fetching. The local read-only audit verified 386 source/input pins,
2,254 sealed artifacts and aggregate arithmetic. No native bot ran locally.

Evidence:

* `benchmarks/plans/sketch5-carried-history-comparison-2026-11-18-v2.json`
* `results/sketch5-carried-history-comparison-2026-11-18-v2/review.json`
* `results/local-carried-history-comparison-review-2026-11-18-v2.json`
* `results/local-carried-history-comparison-analysis-2026-11-18-v2.json`
* `results/local-carried-history-rejection-reuse-analysis-2026-11-18-v2.json`
* `results/local-carried-history-dispatch-failure-2026-11-18-v1.json`
* `docs/history-sampling-efficiency-2026-11-13.md`
* `docs/history-native-results-2026-11-13.md`
