# Guard changes in the completed recovery screen

This is descriptive analysis of the completed 24-game screen, performed while
the separate unchanged 100-game confirmation runs. It executes no actor or
evaluator and selects no new policy parameters. Source data and analysis code
are pinned in `benchmarks/plans/local-recovery-guard-analysis-2026-11-13-v1.json`.
Results are under `results/local-recovery-guard-analysis-2026-11-13-v1/`.

The candidate had 1,152 decisions with complete independent king-risk tables,
plus two emergency decisions. Of 120 logged guard changes, 65 reduced that
table's king-risk fraction, 50 left it equal and five increased it. Three of
the five increases were subsequently undone before committing a move. These
are intermediate guard transitions, not 120 independent game outcomes.

One committed increase is the already documented `screen-101380307-black`,
ply 59: `Kf8-g8` to `Qd6-d5`, from 6/42 to 12/42 fatal worlds in the independent
table. The actual position allowed immediate king capture after the latter.
Another intermediate redirect in `screen-101380309-black`, ply 33, would have
changed 0/8 risk to 8/8; the final king guard reversed it, and the game was won.
Dropping the whole guard pipeline would discard many risk reductions as well.

The current final king guard admits only zero-risk escapes within 0.2 of the
best legal search value. It therefore cannot correct some positive-risk to
lower-positive-risk mistakes. An exploratory query found 11 candidate decisions
with an alternative that had both lower independent sampled king risk and at
least the chosen move's search value. However, this is dominance of two
estimates, not proven policy dominance: the search values and independent risk
table can use different sampled worlds, and neither is a calibrated posterior.

Post-decision truth checks show why a simple replacement is not yet justified:

- In the ply-59 loss above, returning to `Kf8-g8` would remove immediate king
  danger in the actual position. This does not prove a subsequent win.
- In `screen-101380303-white`, ply 106, replacing `Kf8-g8` with `Kf8-f7` would
  reduce sampled risk from 16.2% to 11.4% and slightly increase search value
  from -0.82654 to -0.82556, yet introduce immediate king danger in the actual
  position. The actual move was not immediately fatal.

Across these 11 candidate contexts, the illustrative replacement removed actual
immediate danger once and introduced it once. The frozen opponent had 17 such
contexts, with two removals and one introduction. These counts are descriptive
and correlated; they are not a strength result or a comparison of alternative
completed games. No threshold was tuned to separate the two examples.

Preserve the failed 12.5/24 monotonic-guard experiment. Do not silently combine
it, or a new value/risk rule, into the confirmation candidate. If confirmation
fails, this evidence favors investigating the reliability of belief and value
estimates before adding another blanket veto. Any new decision rule needs its
own mechanism qualification and fresh full-game protocol.
