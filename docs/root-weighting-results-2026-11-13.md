# Fresh root-weighting qualification results

The study completed at 19:41 UTC. It **failed its fixed two-model prediction
gate**. Both models and all negative results are retained; no passing-seed
selection, integration, strength games, default change or upload follows.
The selected submission remains the verified local v5 / arena v4 package.

The exact supervisor 2344255 was verified absent at 19:41:30 with exit zero.
After one closed fetch, the preregistered local archive review passed at
19:42:28. It verified 1,568 local and two remote input identities, reconstructed
all 78 game replays, private views, clocks and outcomes, checked prediction
bindings for 84,926 roots, and independently reproduced weights, metrics,
paired intervals and the original gate. No execution, provenance or forfeit
failure occurred. The run took 1,359.7 seconds. Actual 24-way game concurrency
was verified, using 96 distinct logical CPUs and no GPUs.

## Prediction result

There were 3,433 decisions, 3,368 with nonempty saved roots, and 2,404 eligible
post-opening contexts across 36 opponent/seed pairs. The actual enemy placement
was represented in 854 eligible contexts, and in 1,379 of all nonempty root
samples. These are sampled-root figures, not full-enumerator coverage.

The frozen half-uniform mixture was compared with uniform roots and a
structure-only placement/variant control. Positions were averaged within
games, colors within pairs, then pairs equally. Lower Brier error is better.

| Arm | Hidden-square Brier | Occupied-square Brier | Conditional placement NLL |
| --- | ---: | ---: | ---: |
| Uniform roots | 0.207965 | 0.624993 | 2.633162 |
| Structure-only control | 0.207863 | 0.624713 | 2.631121 |
| Raw seed 2101132001 | 0.202919 | 0.595587 | 2.416070 |
| Raw seed 2101132002 | 0.204097 | 0.596013 | 2.388743 |

Seed 2001 improved hidden-square Brier by 2.43% versus uniform and 2.38% versus
structure. Its absolute improvement intervals were [0.001786, 0.008340] and
[0.001698, 0.008236], respectively, and every gate passed.

Seed 2002 improved by only 1.86% and 1.81%. Its paired 95% intervals were
[-0.000243, 0.007809] and [-0.000339, 0.007703]. It missed the required 2% and
positive-lower-bound conditions against both controls. Occupied-square scores,
conditional NLL and coverage passed for both. Conditional NLL only assesses
contexts where the target placement is represented; it cannot establish
missing-support recovery. Neither model changed a move in this study.

## Collection outcomes, kept separate from model strength

These are outcomes of the **unchanged submitted release**, used to collect
prediction contexts. They are not results for a learned playing policy and
must not be pooled with the previous submission screen to manufacture a pass.

| Opponent | Normal-clock points | Games | Failures |
| --- | ---: | ---: | ---: |
| Auxiliary recovery | 12 | 24 | 0 |
| All-game Resolve | 10.5 | 24 | 0 |
| Idle Budget | 15 | 24 | 0 |

Six preceding safety games also completed without failures, scoring 3/6.
All normal games used 180+2 clocks; safety used 30+0.5.

## What the closed follow-up explains

A separately registered descriptive decomposition passed at 19:44 UTC,
reconstructing saved probabilities without new inference or moves. Its original
aggregate exactly matches the audited primary metric. It uses fixed opponent,
placement-presence and ply partitions, plus predefined extremal examples.
Subgroups are exploratory, non-additive and not new acceptance tests.

Both models improved occupied hidden-square error but worsened empty-square
error: uniform 0.098455, seed 2001 0.102641, seed 2002 0.103864. When the actual
placement was represented, all-hidden error improved from 0.114681 to
0.102466/0.101343. When it was absent, the corresponding errors were
0.251005 versus 0.250306/0.251363: little improvement, or a small regression.
Absent-placement empty-square errors rose from 0.119506 to 0.128381/0.129474.
This is consistent with concentrating on plausible but wrong retained boards;
it does not prove why the network assigns those scores.

Seed 2002's mean hidden error was also slightly worse against Resolve
(0.226358 versus uniform 0.225931), despite improvements against the other
two opponents. The late-game partition, ply 100 onward, shows no meaningful
aggregate improvement for either model. These observations do not justify
an opponent-specific or ply-specific switch fitted to this cohort.

The predefined largest gain for both models was auxiliary game 2101135007,
Black at ply 27: probability on the actual castled king at g1 rose from 6.25%
to approximately 52.6%, with rook f1 rising from 9.38% to 54.2%. The actual
placement was represented. The unchanged bot eventually won, but no learned
decision was played and this is not a causal win claim.

The largest harm for both was Idle game 2101135210, White at ply 32. The true
placement was absent from the 32 roots; the full retained set held 1,455 boards.
The actual h5 pawn's probability fell from 62.5% to 31.8%/34.3%, while the
models increased belief in pieces on the actually empty h7, h8 and c5 squares.
The recorded move was d3c4 and the game was lost. Neither that move nor its
counterfactual outcome was recomputed.

The largest seed disagreement was Resolve game 2101135108, Black at ply 43,
with 262,144 retained worlds and no exact actual placement in the roots. The
models assigned very different probabilities to rook d1 and bishop e3. After
the unchanged bot's e6d7, referee audit found the immediate king-capture reply
h8f8. This shows that a large belief and nonempty search roots can coexist with
a fatal decision; it does not establish that either learned prior would save it.

## Next bounded question

The failed cohort does not authorize changing mixture strength, choosing one
seed or using true-placement presence as an online switch. That presence is
unavailable to the player. The conditional integration design remains dormant.

One distinct hypothesis worth designing next is a root scorer trained for
probability quality **within the enumerator's retained candidate set**, including
examples where the actual full placement is absent. The existing model is trained
for joint board likelihood on public games, then normalized over an arbitrary
small retained set. A direct marginal scoring objective on our own private
histories and candidate sets could address that mismatch. It still cannot add
missing states, and it may fail. Before any fit, freeze grouped game-family
splits, exact inputs/loss/resources, controls, two seeds and a new validation
gate. This closed cohort may inform design/development but is no longer fresh
validation. No such model, protocol, fit or game has been registered here.

Evidence:

- Protocol: `benchmarks/plans/sketch5-root-weighting-qualification-2026-11-13-v2.json`
- Closed status: `results/root-weighting-final-status-20261113-v2.json`
- Independent archive audit: `results/local-root-weighting-archive-review-2026-11-13-v1/review.json`
- All source results: `results/sketch5-root-weighting-qualification-2026-11-13-v2`
- Descriptive protocol: `benchmarks/plans/local-root-weighting-failure-analysis-2026-11-13-v1.json`
- Decomposition/cases: `results/local-root-weighting-failure-analysis-2026-11-13-v1/review.json`
