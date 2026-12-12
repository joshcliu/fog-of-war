# Private repetition in the real controller

The default-off controller integration passed its sixteen-stage qualification
and independent audit. A separate attempt to expand known draw replies failed
its usefulness gate. Further measurement showed that the gate confused a
possible opponent reply with the shared information-set policy's value. Neither
experiment has strength games, Linux qualification or a default change.

## Controller qualification

The controller publishes a private-history witness only after the ordinary
Idle Budget enumerator has finished its update. Certification requires an exact,
never-truncated singleton. It binds the draw hook to the actual search engine,
endpoint and history digest; after all original commit guards it records only
the move actually returned. Interrupted searches retain their completed policy,
and the scoped hook is cleared on return or exception.

Four authentic private prefixes were reconstructed from the initial position:
both opening colors and White plies 104/106 of B game 82810002. No referee board
was used in reconstruction or decisions. Parent/off/on comparisons used real
Stockfish and 64 fixed iterations with the ordinary five-second, 180+2 budget.
Private reconstruction was deliberately completed outside that budget: this
does not qualify online reconstruction throughput.

V1 stopped because the harness expected the new hook attribute on the untouched
parent. V2 corrected that assertion, retained the candidate unchanged and used
fresh seeds/output. All four default-off fingerprints and both opening enabled
fingerprints matched exactly. At ply 106, enabled search marked three draw
nodes. A forced deadline after checkpoint one preserved the same policy and
move as the one-iteration control. All sixteen stages and the independent
214-pin review passed. The final move was still Rd6-d7; the historical value
reported for Rd6-d4 remained about 0.878. This was mechanism evidence, not a
demonstration that the recorded game would be won.

## Targeted expansion: failed gate preserved

The separate prefill hypothesis expanded at most four certified draw-reply
branches immediately after the first saved policy. It used the same native
draw implementation, ordinary Stockfish child evaluation and subsequent CFR
updates. It neither forced a move nor bypassed the final guards.

All nineteen launched stages completed, including the four parent/off/passive/
prefill comparisons. Parent/off and opening parity held. On the development
position, prefill explicitly expanded Rd6-d4 and marked its draw child in
1.22 ms, including an 0.82 ms certificate query. But the declared gate failed:
the passive control's reported value was 0.426 (required above 0.5), and the
prefill value was 0.344 (required at most 0.05). Interruption tests were not
launched after that failure. No source, seed or result was replaced.

## Why the value was not zero

A separately registered measurement left all candidates unchanged and compared
64 and 4,096 fixed iterations with one fresh paired seed. It read both the
historical mean reported to the controller and the final native policy value.
The latter was still positive: prefill was 0.759 after 64 iterations and 0.925
after 4,096. This was not merely stale averaging. Yet Rd6-d4 had **zero root
policy probability** in both enabled versions at both counts.

A structural follow-up expanded the certified private root and independently
checked native observation keys, information-set IDs, official private views
and legal actions. Black cannot distinguish twelve possible White moves,
including Rd6-d4, Rd6-d7, Rd6-d8 and g3-g4. They share one opponent information
set. The enabled policy put all its probability on other moves in this group.
Black's response policy therefore accounts for those branches too; it cannot
condition its response on a hidden White move.

Consequently, “Black could draw after this particular move” is a valid
branch-specific capability, but **does not require the value against Black's
shared current policy to be zero**. Nor is that value an independent best-response
or exploitability calculation. The prefill gate imposed an unjustified condition.
Its failed result remains failed; this explanation does not retroactively pass
it, justify a value clamp, or establish that every solver value is correct.

Native terminal draw recognition is still a legitimate missing-rules repair.
Keep the passive implementation as a qualified experimental checkpoint. Do not
advance prefill or add a draw-value override from this development example.
The next deployment checks would be full-protocol online clock qualification,
Linux parity and fresh safety games; strength requires independent games.
Those should follow current remote ownership and the existing queued Linux
belief-filter qualification. The running A/B/AB cohort stays unchanged.

Evidence:

- [Controller protocol](../benchmarks/plans/local-misty-certified-repetition-controller-2026-11-11-v2.json)
  and [independent review](../results/misty-certified-repetition-controller-review-2026-11-11.json).
- [Failed prefill protocol](../benchmarks/plans/local-misty-certified-reply-prefill-2026-11-11-v1.json)
  and [negative-result audit](../results/misty-certified-reply-prefill-review-2026-11-11.json).
- [Unmodified value trace](../benchmarks/plans/local-misty-draw-value-trace-2026-11-11-v1.json)
  and [information-set audit](../results/local-misty-draw-partition-review-2026-11-11-v1/gate.json).

All local measurements remain separate from Linux and arena evidence. No model,
default, arena submission or live cohort was changed.
