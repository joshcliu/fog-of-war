# Public action proposals: completed game comparison

The fresh V2 cohort completed all eight safety and 48 normal-clock games in
784.35 seconds on 24 parallel Sketch5 lanes. Independent review passed all
60 source pins, 1,277 runtime/input pins, private histories, clocks, outcomes,
112 initializations and turn isolation. There were zero forfeits or evaluator
restarts. Neither screen reaches the preregistered 15-point threshold.

| Opponent | Points | W / D / L | Paired bootstrap 95% score interval |
| --- | ---: | ---: | ---: |
| Uniform root proposals | 11.5/24 | 10 / 3 / 11 | 31.25–64.58% |
| Frozen Fogitos v5 | 13.5/24 | 13 / 1 / 10 | 37.5–75% |

The short-clock safety score was 2/8, separate from strength. No confirmation,
default change or arena upload follows. The first V1 audit failure remains
preserved, even though corrected passive clock reconstruction passes its games.

The learned prior activated on every one of the candidate's 2,374 searched
decisions across all 56 games. Its maximum preprocessing cost was 3.70 ms;
maximum transport/logging discrepancy was 31.0 ms. Against Uniform, 27,289 of
110,756 proposed walks found no expandable leaf; against v5, 19,640 of 121,700
did. It materially changed exploration but did not establish better play.

Exhaustion explains only some losses. Against Uniform, the candidate made
16 empty-belief decisions and three of its eleven losses included any. Against
v5, it made 22 empty-belief decisions; five of ten losses included any and two
ended on emergency moves. Other losses ended with represented immediate danger.
The v5 opponent itself made 46 empty-belief decisions. These descriptive counts
are not paired causal estimates of belief quality.

One concrete inherited defect deserves separate repair before another search
change. In `screen-95420002-white`, ply 100, search/material checking kept
Rd6–d5, but catastrophe pruning changed it to Kh2–g3. The completed independent
risk table assigned immediate king capture to all 1,000 sampled boards for
Kh2–g3, versus 54 for Rd6–d5; all 32 saved search roots also exposed the king
after Kh2–g3. Search value for Kh2–g3 was -1, versus about -0.845 for Rd6–d5.
The actual hidden pawn on h4 could capture on g3. Referee truth was consulted
only after the decision; it is not needed to identify the internal inconsistency.

Code inspection explains the failure: the catastrophe guard increments king
risk *instead of* material risk in fatal worlds. Its material-only replacement
pool therefore regards certain king-loss moves as material-safe. The later king
step searches only that pool within a value band, which can be empty; the final
independent guard requires a zero-risk escape and cannot repair this example.
Across both actors in all 56 games, catastrophe pruning completed 4,267 times,
changed 111 moves, and 25 changes increased the independently sampled immediate
king-risk count. The samples differ from the prune's own sample, so small
differences are not proof of a violation within the prune. The extreme examples
and control flow warrant a separate monotonic-risk diagnostic.

Representative win: `screen-95420001-white` ended with Qd4–h8, selected by search
and retained by every guard; its independent sample had zero immediate king
risk and its search value was about +0.968. The seven-ply win in
`screen-95420012-black` used Qa5 against an exposed e1 diagonal. Neither example
isolates the learned prior's contribution.

Evidence: `results/public-prior-games-review-2026-11-12-v2.json`,
`results/public-prior-gameplay-2026-11-12-v2.json`, and all raw replays/telemetry in
`results/sketch5-public-prior-games-2026-11-12-v2`. The next bounded question is
whether material protection can preserve its existing risk criteria while never
increasing immediate king risk on the same evaluated sample. This is a separate
correctness hypothesis on frozen v5, not advancement of the failed learned bot.
