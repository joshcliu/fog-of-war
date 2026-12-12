# Longer training helps; the two-seed development gate still fails

Training the same budget-conditioned belief decoder for 24 instead of eight
epochs reduced post-opening log loss by **10.26% and 11.14%** across two fresh
seeds. Both improvements have positive paired family-bootstrap intervals. One
seed passed every development requirement; the other failed the comparison of
all-hidden-square Brier against its equally long-trained raw control. The
predeclared rule required both seeds, so the cohort is closed and failed.

This is useful optimization evidence, not a qualified playing model. No
checkpoint is selected, integrated, or added to the submission. The eight
fixed snapshots, earlier failures and all original gates remain preserved.

## Complete comparison

The [registered design](optimization-budget-development-2026-11-13.md) trained
four models from scratch on 954 games in 392 families. Eight fixed snapshots
were evaluated only after all four fits finished: raw and inventory-budget
models at epochs eight and 24 for seeds 2101132001 and 2101132002. Attention
was disabled throughout. The development partition contains 250 games in 98
families; 248 games have eligible post-opening likelihoods. Both partitions
come from the earlier training pool, so this is not fresh held-out validation.

Lower scores are better. Brier scores measure the probabilities represented by
64 generated boards per context, not chess-game outcomes.

| Seed | Model / epoch | Post-opening NLL | Hidden-square Brier | Occupied-hidden Brier | CPU p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| 2001 | Raw / 8 | .50591 | .28555 | .87635 | .182s |
| 2001 | Raw / 24 | .47028 | .27338 | .84153 | .180s |
| 2001 | Budget / 8 | .43434 | .29221 | .89200 | .235s |
| 2001 | Budget / 24 | .38979 | .26889 | .81373 | .234s |
| 2002 | Raw / 8 | .50107 | .28423 | .86777 | .180s |
| 2002 | Raw / 24 | .45480 | .26605 | .82022 | .183s |
| 2002 | Budget / 8 | .42982 | .28955 | .88865 | .235s |
| 2002 | Budget / 24 | .38193 | .26798 | .81641 | .234s |

Each model evaluated 1,975 contexts and generated 126,400 draws. Every budget
draw satisfied the private inventory constraints. Raw controls still produced
90,656–95,352 invalid inventories per model; they are predictive references,
not deployable alternatives. Latency includes full private-prefix encoding,
64 draws, and independent observation/inventory auditing. It passed the
250 ms limit for both candidates; this is not a complete bot-turn measurement.

The budget eight-to-24 NLL gains are .04455 [.04086, .04809] and
.04789 [.04384, .05157], using 10,000 resamples of the 98 families. Both
candidates also improve both Brier metrics versus their budget-eight and
raw-eight controls. Comparison with raw-24 distinguishes the seeds:

- Seed 2001 improves all-hidden Brier by .004495 [.002640, .006449] and
  occupied-hidden Brier by .027805 [.022691, .032963]. All gates pass.
- Seed 2002 worsens all-hidden Brier by .001930; its signed improvement is
  −.001930 [−.003820, −.000045]. Occupied-hidden Brier improves by .003809
  [−.001409, .008669], which remains uncertain. The all-hidden requirement fails.

These are development comparisons, not independent confirmation of a selected
model. Do not choose seed 2001 after seeing that it passed and call it replicated.

## What we learned

The shorter optimization budget was a real limitation for these fits: longer
training improved likelihood and sampled-board probabilities in both seeds,
including against the original eight-epoch raw controls. This differs from the
previous spatial-attention change, which did not improve the paired controls.
It does not establish that simply increasing training indefinitely will help.

The remaining seed-2002 discrepancy is concentrated in the second half of the
hidden squares in the fixed generation order. Relative to raw-24, its early
half Brier improves by .005853, while its late half worsens by .009435
[.006295, .012693]. "Late" here means later *decoded squares*, not later game
moves. Generation order is confounded with board geometry; this comparison
does not prove a causal order effect. Seed 2001's late-half difference is small
and uncertain. The next narrow diagnostic is to decompose the saved draws by
empty/occupied square and predicted piece type before choosing another model
or training budget. No new fit or diagnostic is registered in this report.

The separate [finite-draw audit](finite-draw-belief-audit-2026-11-13.md) ruled out
Monte Carlo estimation bias as the explanation for the *previous* eight-epoch
models' deficits. It did not analyze or replace this cohort's selection metrics.

## Execution and independent review

The exact Sketch5 supervisor 2033238 completed all 18 workers at 16:13:35 UTC,
with exit zero, no execution failures and unchanged provenance. Total duration
was 2,617.37 seconds (43.62 minutes). CPU/GPU qualification selected four
parallel GPU fits on four separate devices; the eight evaluations used
separate CPU lanes. The independent reviewer then recomputed the likelihoods
and sampled-board scores. The resource allocation and original limits were
unchanged.

The supervisor was verified absent at 16:14:53 UTC. The closed study was fetched
once. A separately registered local archive review passed in 3.63 seconds,
checking 2,562 local input hashes, one remote interpreter hash, 320 closed
artifacts, all 24 epochs per fit, the fixed eight snapshot selections, grouped
split, backend arithmetic, worker records, bootstrap calculations and gates.
No source, checkpoint, seed, selection rule or threshold was adjusted.

Evidence:

- Protocol: `benchmarks/plans/sketch5-optimization-development-2026-11-13-v1.json`.
- Closed receipt: `results/optimization-development-final-status-20261113-v1.json`.
- Full archive: `results/sketch5-optimization-development-2026-11-13-v1`.
- Independent local audit: `results/local-optimization-development-review-2026-11-13-v1/review.json`.

No games, default change, arena upload or automation restart follows. The
selected submission ZIP remains byte-identical to the existing release.
