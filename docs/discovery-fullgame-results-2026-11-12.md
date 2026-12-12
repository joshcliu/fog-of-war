# Decision-directed discovery: completed full-game evaluation

The candidate did not advance. All 56 declared games finished in 27 minutes
29.5 seconds on Sketch5, including eight safety games and both 24-game screens.
Up to 16 games played concurrently. The independent completion audit passed;
236 local pins and 1,455 recorded remote hashes were unchanged at completion.
All 112 bot initializations completed and there were no forfeits, clock audit
failures, missing games, or provenance errors. This is not arena CPU equivalence.

| Screen | Points | W / D / L | Advancement |
|---|---:|---:|---|
| Directed additions versus random additions | 10.5 / 24 | 9 / 3 / 12 | Failed |
| Directed additions versus frozen Fogitos v5 | 10.5 / 24 | 10 / 1 / 13 | Failed |

The registered requirement was at least 15 points in each comparison. No
confirmation, promotion, or arena upload follows. Random additions are a matched
mechanism control, not a random-move bot. The v5 comparison changes the whole
controller and therefore does not isolate any one architectural ingredient.
Safety results remain separate: 2/4 against random additions and 3/4 against v5.

## What the traces establish

There were 1,784 accepted candidate decisions in the screens. Exactly one had an
empty belief and used the emergency move: `screen-random-08-black`, a loss.
All 998 decisions against v5 had nonempty beliefs. There were no augmentation
capacity refusals or preparation-deadline refusals in either screen. Thus belief
exhaustion is not the main explanation for this cohort's score.

The initial and refined policies differed on 281/785 comparable decisions
against random additions and 383/998 against v5. Looking at the actual boards
after decisions, the changed policies removed immediate king exposure on one
and four decisions respectively, and introduced it on two and five. These are
local counterfactual checks on the same recorded position, not replayed wins or
losses. They do not establish that refinement is harmful in general or that the
initial policy would have won the game.

The median final tree contained 31,921.5 nodes against random additions and
30,783.5 against v5, near the 32,768 cap. Median refinement iterations were
584.5 and 574. This is evidence of substantial analyzed trees, not a measurement
of useful depth or of the fraction of time spent in the solver.

The read-only trajectory census uses all closed games. Its fixed material-event
rule selects an opponent capture leaving at least three pawns of net material
loss after our next move, measured from before our preceding move. Fourteen of
24 v5 games contain such an event. This is not a blunder label: some winning
attacks also meet it.

## Concrete decisions and limits of the diagnosis

- `screen-random-03-white`, ply 6: Be3 allows the hidden Qa5 to capture Ke1.
  All eight compatible boards were represented. The dangerous board carried
  one eighth of the effective weight. Other moves, including Nc3, avoided the
  actual queen but were dangerous in other compatible worlds. Increasing root
  count cannot fix this particular position; the uncertainty model and
  continuation values determine the choice.
- `screen-fogitos-v5-07-white`, ply 30: Qxa8 led to ...Qxa8, a queen-for-rook
  exchange. All 20 compatible boards were represented. The true root valued
  Qxa8 at -0.739 and Qc6 at +0.297, while the aggregate valued Qxa8 at +0.0196
  and Qc6 at +0.00448. The search recognized the bad outcome in the true world;
  its aggregate still preferred the gamble. Knowing the true board afterward
  does not prove that this was the wrong decision from private information.
- `screen-fogitos-v5-03-white`, ply 32: Qxe6 was met by ...Rxe6, producing an
  eight-pawn net loss by the following move. The true board was absent from the
  40 roots drawn from 372 compatible boards. Missing the exact board alone does
  not prove that all equivalent recapture threats were absent.
- `screen-fogitos-v5-09-white` is a useful winning counterexample. Qxe7,
  ...Rxe7, Rxe7 sacrificed material, but subsequent doubling of the rooks on
  the e-file ended with the black king capturable on g8. A blanket sacrifice
  penalty would not be justified by the losing examples.
- `screen-fogitos-v5-02-black` won after a queen-for-minor exchange earlier in
  the game. Its final promotion lured the king onto f1, where Nd2 could capture
  it. `screen-fogitos-v5-04-white` converted with a bishop and pawn: b7 was
  followed by ...Ka7, allowing Bc5xa7. These are observed continuations, not
  claims that the bot planned the entire sequence.

The mechanism diagnostic's two repaired choices did not transfer to a passing
strength screen. More threat-selected worlds are insufficient as the next main
research direction. A larger change should improve how continuation values are
computed or how search allocates work, while keeping support uncertainty visible.
The separate zero-both-reach sparsity census also failed its declared criterion:
13.93% median avoidable nodes, almost all frontier leaves. That particular simple
pruning shortcut is deferred.

## Evidence

- Protocol: `benchmarks/plans/sketch5-discovery-fullgame-2026-11-12-v1.json`
- Independent audit: `results/discovery-fullgame-review-2026-11-12-v1.json`
- All closed-game risk analysis:
  `results/discovery-fullgame-closed-analysis-2026-11-12-v1-final.json`
- Trajectory census, with input hashes:
  `results/discovery-trajectory-analysis-2026-11-12-v1-final.json`
- Sparsity census: `results/solver-sparsity-analysis-2026-11-12-v1.json`

All board-truth inspection was post-decision. No candidate received replay truth.
The frozen default, historical opponents, automations, and arena submission are
unchanged. The job is terminal; do not restart or reroll it.
