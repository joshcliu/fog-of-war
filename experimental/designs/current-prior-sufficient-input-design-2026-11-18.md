# Preserve the learned target while avoiding redundant history encoding

Status: design only. No successor implementation, seeds, protocol or job.

The late PGAS comparison changed the history target and also paid for its neural
scoring. It produced fewer completed sweeps and worse overall prediction. The
next bounded hypothesis is computational equivalence: retain identical policy
probabilities while reducing the cost of obtaining them. This can distinguish
an inference-budget problem from a poor modeled target more clearly than a
different model, mixture weight or enlarged clock.

The frozen `Policy('current')` uses current visibility and pieces, own castling
rights, an en-passant inference, the previous own move, fixed clock, ply, legal
actions and current action descriptors. It slices off the 14 memory planes before
the convolution. Current `feature_from_history` nevertheless walks every earlier
observation and constructs every historical decision menu on each cache miss.

An alternative adapter can derive the exact current inputs from the hypothetical
opponent's permitted history. Own castling rights require the private sighting
and own-move history; never substitute an opponent's hidden rights. En passant
must use the actor's last two observations and the qualified private inference,
not an omniscient FEN field. Last own move and ply must be identical. Retain the
private legal-menu check. Ignore long-term-memory fields only for the asserted
`current` architecture, never for a future memory model.

Cache network probabilities by the actual encoded current inputs, legal action
order and descriptors. Equal current features can legitimately reuse a policy
evaluation across different hypothetical histories. That must not collapse the
histories, their repetition contexts, proposal probabilities, or accumulated
target mass. This is memoization of a deterministic function, not state merging.

Qualify both frozen model seeds: probability equality against the independent
full-history encoder, hidden-input redaction, castling/en-passant and capture
cases, cache eviction, pause/resume, and identical completed sampler histories
and log targets at fixed work. A counterexample blocks timing comparisons.
Register the corpus, seed ranges, memory ceiling, throughput criterion, same-clock
arms and inference-quality gates before running. Preserve the failed prior
cohort; a repaired adapter needs a new output and fresh sampling seeds.

Do not assume the optimization will suffice. Even exact target preservation
cannot guarantee a good opponent model, good finite-chain mixing or stronger
play. If it qualifies, a separately tested sequential private interface and
matched games are still necessary for a new checkpoint.
