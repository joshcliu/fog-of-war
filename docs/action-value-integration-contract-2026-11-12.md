# Learned proposals and the existing commit path

This source audit is preparation, not an integrated candidate, new learning
protocol, or permission to change the running paired-advantage study. Any playing
integration remains conditional on that study's complete offline gates.

## The baseline action has already passed the guards

The collector calls `Controller.play`, then uses its returned move as Original.
The alternative is the highest solved-probability legal action excluding that
returned move (`benchmarks/stateful_actions/worker.py`, `alternative` and the
parent branch). The feature exporter consumes precisely those two actions.

In `benchmarks/misty_deadline_contract/adapter.py`, the sequence is:

1. `strategy.pick_move(view)` returns the engine/policy choice.
2. Castling is normalized and `runtime.finish_king_guard` checks that choice.
3. The controller publishes its decision and assigns `self.own = chosen`.

Consequently, inserting a model before the first guard would change the meaning
of Original and may also change which action is Alternative. In parent 643,
the raw search choice was `c3c2`, but the recorded Original was the blocking
move `c6d7`. A hook that uses the raw choice would no longer use the same baseline
and could choose a different second action. This is a deployment feature mismatch
even though the model itself encodes both actions symmetrically.

Replacing the return value after `Controller.play` has the opposite problem:
it bypasses the guards and leaves `self.own` describing a move that was never
emitted. The next private observation update consumes `self.own`, so this can
corrupt belief history in addition to changing the current move. The diagnostic
branch RPC explicitly updates that pending move; an ordinary return-value
replacement does not.

## Required integration ordering

A future implementation needs a preview/finalize boundary. First obtain the
normal guarded baseline without publishing a different own action. Build the
registered pair from that baseline and the solved policy. Treat the model's
answer as a proposal, then apply the applicable final commit checks to it and
record only the resulting emitted move. Keep a valid guarded baseline available
if the optional model work is unavailable or exceeds the remaining allowance.

For the collection controller, the material and catastrophe methods are
explicitly disabled in `benchmarks/action_value/capacity_actor.py`; immediate
royal-capture preference and the independent king-risk table still matter.
A deployment must use its actual enabled stages rather than assuming that
calling only `finish_king_guard` reproduces every supported controller profile.
Deadline recovery must also retain a completed checked decision, never an
unvalidated neural proposal. No additional engine call or guard recomputation
may silently receive a fresh turn budget.

Qualification should verify default-off policy/RNG parity, exact equality with
the collector's private feature construction, consistent canonical castling,
safe behavior when the proposed action is rejected, and next-observation
agreement after recording the final action. The consumed parent-643 failure is
a development regression, not fresh evidence of playing improvement. Fresh
on-policy safety and strength tests are still needed after any offline pass.

No controller, collector, model, guard, or default was changed by this audit.
See [the concrete replay analysis](action-value-learning-results-2026-11-12.md#replay-explanation-of-the-adverse-override)
and [the frozen paired study](paired-advantage-design-2026-11-12.md).
