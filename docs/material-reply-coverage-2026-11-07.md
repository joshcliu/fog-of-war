# Material losses: legal reply coverage and earlier action choices

The completed Linux cohort's persistent material losses are usually represented
in the saved search roots. Among 74 events in losing games, the eventual reply
was legal and produced the recorded class of material loss in at least one saved
world in **49 events**. Ten had no roots, and fifteen missed that particular
reply. This strengthens the earlier piece-presence observation into a legal
continuation check, but does not prove that the loss was avoidable.

## Complete private forecast

The registered Sketch5 job exported all 5,830 candidate decisions from all 120
games. Its forecast process received only the current private observation, the
chosen own move, saved hypothetical roots and coverage metadata. It checked root
compatibility and own-move legality, applied the official Fog of War rules, and
enumerated legal immediate replies. Forecasts were written and hashed before a
separate process joined actual replies, results or referee material.

Six contracts passed: preceding capture credit, en passant, quiet promotion,
king termination before an opponent reply, color mirroring, and empty support.
The forecast process completed in 91.04 seconds with about 94 MB peak RSS.
No new search, Stockfish call or game ran. No current root failed the official
fresh-position terminal check. Historical repetitions are not reconstructed.

The original final report failed with a duplicate `decisions` dictionary keyword.
Both the complete private forecasts and event join had already been written.
The failed run is preserved. A separate registered, standard-library accounting
repair verified all 385 original pins and ten repair pins, reconstructed the
join exactly and wrote a new summary. It did not reselect inputs, rerun forecasts
or change any criteria. The remote job remains recorded as failed; the repaired
accounting is a separate artifact.

## Results

Persistent means at least 300 cp lost across our move and the opponent reply,
with a drop of at least 300 cp still present two plies later. This uses the
unchanged earlier accounting convention; it is not a blunder label.

| Saved-root classification | Losing games | Draws | Winning games |
| --- | ---: | ---: | ---: |
| Actual damaging reply represented | 49 | 8 | 16 |
| Another damaging reply represented, actual reply absent | 14 | 1 | 1 |
| No large material reply represented | 1 | 0 | 0 |
| No sampled roots | 10 | 0 | 0 |
| Total persistent events | 74 | 9 | 17 |

Thirteen of the 49 represented persistent events in losses were opponent
promotions. Across all material events, including those later recouped, the
actual reply was represented in 108/145 loss events, 46/52 draw events and
131/141 win events. Thus represented material losses can also occur during
successful play and cannot simply be vetoed indiscriminately.

The full current belief and original 1,000-world guard samples were not logged.
An absent reply in 32 search roots does not tell us whether it was absent from
retained support. Conversely, an included reply does not establish that its
search branch was expanded or correctly valued. Root counts are not calibrated
probabilities.

## Completed action comparison: is the material loss already forced?

The first persistent event exists in 35 losing games, nine draws and fifteen
wins. A descriptive first-event split found a represented reply in 24/35 loss
games and an emergency decision in four; fourteen were already behind in
material. The registered follow-up included the first event and the two
preceding own decisions from every such game, including all outcomes and empty
supports. This is explicitly outcome-selected development analysis.

All 177 private contexts completed on Sketch5. The chosen-action calculations
exactly matched the preceding sealed forecasts. Independent closed inspection
verified 388 pinned inputs, file seals, process outcomes and every comparison's
arithmetic; it did not rerun the official chess rules locally.

At the first persistent event, **19/35 losing-game positions** had an alternative
with lower estimated immediate material loss, no higher sampled king-loss count,
and a value within the existing 0.2 search-value band. However, the same criterion
also found alternatives in **13/15 winning-game positions** and **8/9 draws**.
That distinction matters: a blanket material-loss veto would change many moves
in successful games too. This diagnostic does not justify such a veto.

The result leaves two concrete questions: whether later search correctly values
represented threats and compensation, and whether the separately sampled guard
worlds represent the same threats. Neither is answered by the logged root set.

For each private root and every available own action, it enumerates immediate
opponent captures and promotions. It records immediate king loss separately
from worst immediate net material loss, including our capture credit. It asks
whether an alternative reduces sampled material loss without increasing the
sampled king-loss count, and separately whether it lies inside the existing
0.2 search-value band. No alternative is played and no new policy is selected.
The chosen-action calculations must exactly reproduce the preceding sealed
forecasts before any outcome-group summary is accepted.

This comparison distinguishes a plainly available short-term improvement from
a fork or already deteriorated position. It does not model recaptures beyond
the opponent reply, compensation, opponent choice probabilities or full-game
minimax value. Equal king-loss counts may involve different worlds. It therefore
supports designing a later experiment, not declaring recovered wins.

## Evidence

- [Reply-coverage protocol](../benchmarks/plans/sketch5-material-reply-coverage-2026-11-07-v1.json)
- [Preserved report failure](../results/sketch5-material-reply-coverage-2026-11-07-v1/failure.json)
- [Forecast seal](../results/sketch5-material-reply-coverage-2026-11-07-v1/analysis/forecast-seal.json)
- [Accounting repair protocol](../benchmarks/plans/material-reply-accounting-repair-2026-11-07-v2.json)
- [Repaired closed summary](../results/coverage-followup-2026-11-07/material-reply-closed-review-v2.json)
- [Action-frontier protocol](../benchmarks/plans/sketch5-material-frontier-2026-11-07-v1.json)
- [Completed action matrices and grouped comparison](../results/sketch5-material-frontier-2026-11-07-v1/audit.json)
- [Independent closed inspection](../results/coverage-followup-2026-11-07/material-frontier-closed-review.json)

The separate Mac transfer-order screen completed at 9.5/24 (6W/7D/11L), with no
technical failures. It failed its advancement threshold; its independent terminal
audit passed. No results are pooled
across hosts, no failed candidate is reopened, and no default or arena submission
changes.
