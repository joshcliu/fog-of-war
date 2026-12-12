# Fixed opponent prior: observation prediction

The existing native visible-board opponent model improved the registered
observation-prediction log score by **16.2% versus uniform distinct worlds** and
**16.6% versus uniform legal transitions**. Both opponent families improved.
The overall gate nevertheless **failed**: one selected position had no compatible
support after our move and its private observation. No bot integration, strength
games, source upload, or default change followed.

This separates estimated likelihood from Stockfish danger. It tests whether a
fixed behavioral model predicts what we will observe, not whether threatening
worlds deserve extra search. It also does not establish a calibrated posterior
over complete histories or an improvement in playing strength.

## Protocol and information boundary

- [Selection](../benchmarks/plans/macos-misty-observation-prior-selection-2026-11-03-v1.json)
- [Registered study](../benchmarks/plans/macos-misty-observation-prior-2026-11-03-v1.json)
- [Runner](../benchmarks/misty_observation_prior/study.py), [native model probe](../benchmarks/misty_observation_prior/policy.cpp)
- Evidence: `results/macos-misty-observation-prior-2026-11-03-v1/`

All 40 normal-clock games from the completed provisional-v1 opponent cohort
were included: auxiliary recovery and earlier bounded Misty, ten numerical seed
pairs per family. These are historical development games, previously reviewed
and sometimes used for different sampling diagnostics. They are not untouched
validation games. No model parameters were fitted here.

Selection used complete, reconstructible current supports of at most 256 worlds,
between plies 10 and 120. Up to four evenly spaced eligible turns per game gave
121 queries. Nine games had no eligible queries and were retained in the record.
One query lacked an own-post observation and was censored without replacement.
The remaining 120 queries came from 19 numerical seed groups.

An exporter supplied stored roots, own moves, and private observations only
through the observation after our move. Each prediction process reconstructed
that support and verified it against the frozen native enumerator. It then
enumerated hypothetical opponent replies and sealed all prediction masses.
Only the separate final scoring process opened the next private observations.
No actual opponent action or referee board entered a prediction.

The probe calls the existing `native/knowledge.hpp::opponent_policy` directly:
visible captures, promotion, centralization, pawn advancement, castling and
visible safety scores; softmax temperature 0.8; 80% softmax plus 20% uniform
legal actions. Eight contracts checked native/reference legal sets, special
moves, probability floors, hidden-observation invariance for both colors, and
the distinction between state counts and transition masses.

All arms start with the same uniform retained parent support after conditioning
on our move and own-post observation. A common king-continuation condition
removed ten impossible parent occurrences. The comparison is:

1. Uniform mass on distinct successor FENs.
2. Uniform parent mass followed by uniformly selected legal opponent actions.
3. The same parent mass followed by the fixed opponent policy.

Each arm aggregates successor mass by the observation it predicts. Recognized
terminal successors map to END. A fixed 1% OTHER bucket accounts for observations
outside the represented support. Repetition cannot be reconstructed from a
single retained FEN and is not claimed to be modeled. Duplicate paths contribute
to the transition models; the distinct-state control counts each FEN once.

## Completed result

All 44 locked local processes completed, with 767 source/input pins unchanged
and zero integrity failures. The new native probe's SHA-256 is
`84958174ef1449c0c34e961f78875670bdb5c81b300f2e9ce9918cc9120a6353`.
There were 2,974 parent-world occurrences, 82,149 transitions and 60,652 distinct
successor occurrences across queries. No Stockfish or GPU was used.

The registered aggregate first averages queries within numerical seed groups,
including both colors, then gives the two opponent families equal weight.
Lower scores are better.

| Model | Log loss | Brier score |
| --- | ---: | ---: |
| Uniform distinct worlds | 1.97282 | 0.69965 |
| Uniform legal transitions | 1.98174 | 0.70926 |
| Fixed private-observation prior | 1.65271 | 0.65741 |

Paired bootstrap intervals resampled numerical seeds within each family. The
95% intervals for log-loss reduction were **0.112–0.512 nats** versus distinct
worlds and **0.142–0.505 nats** versus uniform transitions. Family log losses were
2.09025 → 1.75129 against auxiliary and 1.85540 → 1.55413 against earlier Misty.
These are historical predictive comparisons, not win-rate confidence intervals.

The median native-model subprocess took 3.38 ms; the slowest complete Python
forecast took 653 ms. These Mac measurements include different work from live
CFR and do not establish a Linux in-game budget.

Every efficacy requirement passed: at least 5% relative log-score improvement
against both controls, positive paired interval lower bounds, noninferior Brier
score, and no material family regression. Required sample counts also passed.
The **no-empty-forecast requirement failed**. The protocol was not amended and
the gate remains failed.

## Empty support and representative predictions

At parent 1643105 White, ply 36, the belief had two boards. After `Re1–c1`, neither
matched the newly delivered observation. The continuation filter removed zero;
ordinary observation compatibility exhausted the support. All arms therefore
returned the registered all-OTHER distribution. Its coarsened score is zero
because it predicts no specific observation at all; it is not a successful
forecast. This is precisely why the separate coverage gate was required.
The earlier loss review already found absent truth in this game. Weighting the
remaining worlds cannot restore discarded support.

Post-result examples were chosen as the two largest gains and two largest
regressions, plus the empty case. They are descriptive and do not select a bot:

- Parent 1643104 Black, ply 23: the opponent could see our rook on d8 and played
  `Rd1xd8`. The model assigned the resulting observation 75.0%, versus 2.30% under
  uniform states. There was only one parent world, so this is action prediction,
  not evidence of improved uncertainty over the parent state.
- Auxiliary 1642104 White, ply 46: the opponent saw our rook on e3 and played
  `Bc5xe3`. The observation probability rose from 0.135% to 7.52%, across twenty
  possible parent worlds. It remained far from the most likely forecast.
- Auxiliary 1642101 Black, ply 27: the model heavily favored taking the visible
  queen on e6, but the opponent played `Qd1–g4`. The actual observation's
  probability fell from 2.36% to 0.471%.
- Parent 1643106 Black, ply 77: the opponent saw a knight on g5 but played
  `f4–f5`. The actual observation's probability fell from 20.7% to 3.55%.

The saved `post-result-review.json` includes the relevant player's private
pieces, moves, forecasts and scores. A descriptive query-weighted split shows
gains in both 23 singleton-parent queries and 96 multiple-parent queries. This
post hoc split is not a new gate or evidence of calibrated hidden-state weights.

## Next boundary

The result supports further investigation of likelihood information while
rejecting this forecaster as a universally available component. The next design
question is an advisory model with an explicit unsupported result: it must never
replace a current belief with an empty one or present all-OTHER as confidence.
Its interaction with the unchanged parent policy, coverage failures, deadlines
and posterior ranking would need a separate protocol and fresh prospective data.
No adjusted coefficients, new gate, bot patch, or follow-up game batch is launched.

## November 6: the predictive gain comes from captures

A retrospective decomposition retained all 120 scored queries and their original
family/seed/query weights. It verified every sealed prediction hash and classified
the already-recorded opponent reply as capturing or quiet. No forecasts, model
parameters or original gate changed. The contributions below sum exactly to the
original 0.3201-nat improvement over uniform distinct worlds.

| Realized reply | Queries | Mean log-loss gain within category | Contribution to overall gain |
| --- | ---: | ---: | ---: |
| Capture | 30 | +1.9868 nats | +0.4569 nats |
| Quiet | 90 | −0.1776 nats | −0.1368 nats |

The model improved 28 of 30 capture cases against either control. Against
uniform legal transitions, it worsened 66 of 90 quiet cases and improved 22;
the remaining two tied. Against uniform distinct worlds, it worsened 51 quiet
cases and improved 37. The one empty-support query remains in the quiet group
with its original scores; it is still a failed coverage case.

The direction repeats in both historical opponent families: capture/quiet
mean gains against uniform distinct worlds were +2.1064/−0.2255 nats for
auxiliary recovery and +1.8539/−0.1312 for earlier Misty. These are descriptive
subgroups of correlated historical data, not fresh significance tests.

This narrows the interpretation of the earlier 16.2% aggregate gain. The model
is useful at anticipating observed captures in this sample while assigning less
probability to many quiet replies that actually occurred. It does not establish
generally better hidden-state weights. A future policy cannot select the
"capture" model using the actual future reply; any gating must depend only on
the available private history or a hypothetical opponent's private view.

One possible use to investigate after the running cohorts finish is tactical
search allocation rather than belief pruning. Source inspection shows that
`_rust_expand_and_seed` already expands every child of a selected node and seeds
their values in a batch; simply reordering that child's move list would not add
reply coverage. A useful allocation intervention would have to change which
leaf is expanded next, preserve exploration of quiet alternatives, and be checked
against the existing PUCT/strategy selection. This is a design question, not an
implemented or selected candidate. No new model-enabled games are authorized by
this decomposition.

Reproducible analysis: `benchmarks/misty_observation_prior/capture_review.py`.
Immutable results, all query rows and source hashes:
`results/macos-misty-observation-prior-2026-11-03-v1/capture-decomposition-2026-11-06.json`.

At 04:02:35 UTC November 4 the existing Linux worker/PID 1500034 was verified
live. Its partial screens were early 4/8, shield 1.5/8, captor 5/8, all with zero
failures: 24/72 strength games complete. All 24 safety games passed. The cohort
and its source lock remain unchanged; no candidate has been selected.
