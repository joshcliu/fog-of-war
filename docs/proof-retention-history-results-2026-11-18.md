# Remembering contradictions improves support slightly, but does not qualify

The complete Sketch5 comparison ran 88 filters over 44 archived private histories
and passed all 44 independent paired audits. The registered usefulness gate
failed. Frozen Fogitos v5 remains unchanged; this was an inference experiment,
not a match or a new submission checkpoint.

Both arms retained compatible sampled histories, resumed unfinished work, used
the same frozen opponent model, and received the same per-turn allowance. The
experimental arm additionally cached exact proofs that continuations contradicted
observations. The combined implementation passed component parity, interruption,
probability-accounting and controller qualification before evaluating histories.

| Measurement | Retention only | Retention plus contradiction proofs |
|---|---:|---:|
| Current forecasts, of 393 native-live queries | 384 | 384 |
| Supported forecasts, of 393 | 233 | 242 |
| Supported late forecasts, of 219 late queries | 95 | 99 |
| Hidden-piece Brier, lower is better | 0.23291 | 0.23198 |
| King-location Brier | 0.60077 | 0.62948 |
| Action-risk Brier | 0.03288 | 0.03286 |
| Peak measured service memory | 661 MiB | 700 MiB |

Support increased by 2.29 percentage points, below the registered ten-point gain.
Late support remained below 50%. Frozen v5's corresponding hidden-piece Brier
was 0.22306 and action-risk Brier was 0.00928. The family-paired 95% interval for
the hidden-piece improvement over the retained-history control was
[-0.00386, 0.00560]; this does not establish an improvement. King prediction
regressed against that control. Integrity, clocks, memory, mechanism activation
and representation checks passed; coverage and prediction requirements failed.

Nine missing forecasts were counted with the registered penalties. This matters:
over the 384 queries where both arms returned current boards, their hidden-piece
errors were 0.19149 and 0.19054 versus v5's 0.22461. However, on the 209 **late**
queries where both returned current boards, the errors were 0.19753 and 0.19829
versus v5's 0.16573. Late weakness therefore persists after excluding missing
forecasts; it is not solely a penalty artifact.

## Concrete histories

These examples were selected after scoring for explanation, not fresh validation.
All decisions were made from private inputs. Referee locations below were opened
only for post-decision analysis.

- **Auxiliary 461117212, White, ply 64 (case 19):** the proof arm returned five
  placements with effective sample size 1.095. It put 95.44% king probability on
  h8 and 4.56% on e8; the actual hidden king was on b8. The retained-history
  control's one partial-exact placement happened to put it correctly on b8.
  This is sample impoverishment and a misleading current readout, not a false
  contradiction proof. By ply 80 the control had completed its exact update;
  the proof arm still relied on a small sampled bank.
- **Misty Opening 729117406, White, ply 24 (case 31):** the control returned one
  placement, while the proof arm returned five with ESS 2.77. Hidden-piece error
  improved from 0.727 to 0.220. Both still missed the actual king on g8: the
  proof arm assigned e8/d8, and the control assigned e8. More placements helped
  part of the board without repairing the missing castled-king possibility.
- **Misty Opening 729117405, White, ply 24 (case 29):** the retained bank had one
  correct placement; the proof arm had no surviving sampled placement and used
  one partial-exact placement. Both found the king but the latter missed other
  pieces. Neither qualified as supported. The opposite outcomes in cases 29 and
  31 caution against treating a few retained samples as a reliable posterior.
- **Auxiliary 461117202, White (case 3):** both arms lacked a current forecast at
  plies 64, 72 and 80. Contradiction sharing did not rescue the exhausted output.

The mechanism was active: 37 streams used proofs, with 1,255,220 total proof hits
and 753,165 archived certificates. Yet fresh positive histories fell from
417,841 to 361,480 within similar total charged time. That does not isolate an
instruction-level slowdown, because the stochastic paths and subsequent work
also changed. It establishes that many proof hits did not translate into broad
coverage on this workload. Among late sampled-bank queries, 14/66 control and
20/73 experimental readouts had ESS below two.

## Execution and decision

V2 completed in 399.43 seconds using 24 disjoint four-logical-CPU lanes. All
measured decisions stayed within their allowance; maximum ratios were 0.978 and
0.981. Diagnostic serialization was recorded separately. Parallel shared-host
results do not imply arena hardware parity.

The remote audit checked 2,989,528 source records, 2,654 independently replayed
source paths, 3,219 carried paths, every saved certificate and lineage arithmetic.
The local read-only review verified 506 source/input pins and 4,516 sealed
artifacts, and recomputed the aggregate metrics. Late full posteriors were not
enumerated; empirical ESS and correct weight mechanics do not guarantee coverage
of the actual state. The V1 missing-input failure remains preserved separately.

Do not integrate this result or launch strength games from this protocol. The
next design question is how to regenerate diverse **compatible** histories before
the retained distribution collapses. Avoiding known dead ends alone did not
provide that capability. Review prior suffix-reconstruction and rejuvenation
designs before registering a successor; none is registered by this report.

Evidence: `results/sketch5-proof-retention-histories-2026-11-18-v2/review.json`,
`results/local-proof-retention-review-2026-11-18-v2.json`, the frozen V2 protocol,
and per-case projections/evidence in the same output directory.
