# Joint placement model: search interface constraints

This is a code-based integration review while the frozen four-model prediction
study runs. It changes no candidate, training objective, gate or live input.
Integration is conditional on that study's completed review and needs a separate
protocol. The current prediction study remains useful even if no integration is
admitted.

## What the model can supply

`research/selfplay/joint_belief.py` can score a complete enemy piece placement
conditioned on the player's encoded private history, or sample a placement.
Its constraints enforce current observations, total surviving enemy units and
one enemy king. It does not reconstruct a sequence of enemy actions, enemy
castling rights, hidden en passant state or an opponent's recurrent policy state.
Consequently it cannot directly replace either Misty's enumerator or a
counterfactual frontier-value function.

The distinction suggests two separate interfaces, not one combined change:

1. **Choose among retained compatible worlds.** Score placements already in a
   published enumerator snapshot, then use those scores to allocate search
   roots. This keeps each selected world's original history-derived rights and
   state. It cannot recover a world that has already disappeared from the
   retained population.
2. **Propose new approximate worlds.** Sample from the model independently of
   retained support. This could help when support is missing, but the proposal
   needs a separate history-feasibility assessment and explicitly approximate
   search semantics. Matching the latest view is insufficient certification.

The first is the narrower initial interface if the model qualifies. The second
addresses support recovery and remains a separate architectural question. Neither
should be advertised as fixing both root selection and belief exhaustion.

## What the current code makes explicit

`LedgerEnumerator.sample_root_fens` in `benchmarks/misty_bounded/adapter.py`
validates the published snapshot and samples indices uniformly without
replacement. `iter_positions` exposes the retained population. A prospective
model-based selector must retain endpoint, digest and generation validation;
scoring an old snapshot and returning its worlds after a belief update is invalid.

The archived Mac private-castling engine's `engine_v2.py` calls the same sampler
from Stage 1 root construction and from material/prune guard routines. Its hash
is `d1fc263384ea996d0290ae8ec610562439c0a6eb817a812bf60bdbe3d75068b7`.
This is an inspected archived implementation, not a claim that the current
Linux artifact has an identical hash. Before an integration, inspect its exact
frozen source as well. A global sampler replacement could silently change guard
evidence as well as search support; isolate the intended root-selection call and
give it an explicit RNG stream. Guard behavior needs its own unchanged-input
check, rather than assuming root-sampling parity implies guard parity.

`research/recovery.py` illustrates the stronger certificate used by existing
replay recovery: each accepted state descends from a consistent checkpoint
through every recorded own action and observation. New neural placements do not
come with that certificate. Replaying from an earlier checkpoint with neural
guidance is a different algorithm from inserting a guessed current board.

The bounded controller starts its clock before observation processing. Private
history encoding, scoring, selection and any failed proposal attempt must fit
inside that same turn allowance. A missed deadline must keep the already
completed decision rather than cause a new late inference or discard search.

## Probability semantics that must be decided before games

A board proposal probability is not a Stockfish score or a danger score. It is
also not the Resolve gadget's adversarial root weight. Replacing one with
another changes the game being solved.

If nonuniform selection is only intended to reduce estimation variance while
retaining a uniform-world objective, the integration must use the corresponding
inclusion/importance weights throughout the relevant calculation. With sampling
without replacement, these are not generally obtained by dividing by a single
draw probability. Alternatively, deliberately changing the target distribution
to the learned opponent model is a separate hypothesis. Both choices require
an explicit root/readout contract, not just a weighted `rng.sample` replacement.

The network scores placements, whereas retained states may differ in hidden
rights while sharing a placement. Naively copying the same placement likelihood
onto every such state can multiply that placement's mass by its number of state
variants. Grouping and the conditional distribution over those variants must be
declared. There is no automatic neural posterior over unmodeled rights.

## Requirements for a subsequent diagnostic

Before any strength screen, fix the intended target distribution and candidate
pool rule, then test snapshot consistency, default-off parity, deadline retention,
duplicate-placement handling and CPU cost on authentic private histories. Report
coverage and calibrated prediction separately from decision quality. Keeping a
uniform component can preserve support but does not establish accurate weights
or guarantee that rare king threats receive adequate search.

For newly generated worlds, add necessary historical-inventory checks. For
example, captured enemy pawns plus live enemy pawns leave a finite promotion
budget; extra surviving or captured queens/rooks/bishops/knights must fit that
budget. Such a check can reject some impossible placements but still does not
prove path reachability or all earlier observations. Treat it as a necessary
condition, not full recovery.

No pool size, mixture coefficient, candidate or next fit is selected here. The
running study must finish first; its test set cannot become a tuning set for the
subsequent playing experiment.
