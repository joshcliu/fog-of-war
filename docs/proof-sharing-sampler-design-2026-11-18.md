# Sharing certified contradictions between hidden-history proposals

The retained-history comparison completed 48 filters but missed its coverage and
prediction gates. Retention sometimes preserved useful boards, yet populations
could collapse to one or zero hypotheses. In three inspected streams, 35–72% of
complete zero-compatible-move scans revisited a previously disproved canonical
state at the same history depth and repetition context. These are record counts,
not fractions of runtime or promised speedups. The earlier deterministic rules
cache and lookahead studies remain separate negative results.

This opt-in inference component shares completed impossibility proofs between
proposals. It changes no playing bot. A full scan certifies a state only if every
legal continuation either contradicts private observations or has its own
previously completed contradiction proof. One failed sampled continuation never
certifies its parent. A scan of an unfinished menu suffix cannot certify the whole
state. Keys include the canonical board (castling, en passant and halfmove state),
repetition history and ledger depth. Proofs record the last observation needed
and their child dependencies. The borrowed owner enforces an immutable private
history prefix, side and opponent model. The model assigns positive probability
to every legal opponent action; pruning is structural, not a likelihood cutoff.

When a proof removes a source or a continuation, the proposal distribution and
importance factor are updated together. Source mass is held in a resumable
segment-tree index; deleted sources have exactly zero possible contribution to
the current endpoint. Surviving sources are sampled proportionally to remaining
mass. Each continuation keeps its original model probability and the sampler
records the remaining compatible mass. Global likelihood scales survive exact
parent normalization. Completed negative work survives later observations,
alongside the existing resumable copied trajectory. The exact parent is untouched.

The proof cache has a 128 MiB accounting budget. When full it refuses additional
certificates and continues sampling without deleting existing proofs or belief
work. This is not a guarantee of bounded total process memory: the index, audit
records and parent also consume memory and the study enforces a separate 4 GiB
process address-space cap. No claim is made to retain every possible world.

The first study qualifies mechanics against independent Python chess rules.
Three fresh six-ply histories, both perspectives, plus six explicit rules cases,
are each tested with uniform and frozen learned priors: 24 case/prior pairs.
Each uses unexpanded, partially enumerated and completed parents. Each 512-trial
run is repeated with one primitive per service call; outputs, proofs, removals
and RNG state must match. Fixed trial counts are diagnostic controls, not playing
search targets. An adaptive bounded-importance check compares the empirical
unnormalized distribution with exact enumeration. It makes no claim about
unbiased estimates when stopping on a wall clock.

Forty-eight streams append new observations during a partial scan or before an
unread completed result is acknowledged. Parent progress and changed normalization
cannot publish a stale endpoint. The qualification also checks default-off parity
with the frozen previous native library, zero-time inertness, zero proof capacity,
invalid deadlines, model/history mutation, ownership violations and independently
corrupted certificates/weights. Every certificate dependency and every sampled
path is rechecked after saving. At least one dependency proof, source removal
and proof hit must occur, otherwise the mechanism gate fails.

Execution uses up to 24 disjoint four-logical-CPU lanes on Sketch5 under the
source/compute locks, a 4 GiB child cap, a 240-second case timeout and a 30-minute
study watchdog. Any correctness, provenance or resource failure stops admissions
and preserves evidence. No rerolls or automatic games follow. Passing mechanics
would justify a separately registered equal-clock history comparison; it would
not establish a stronger bot or replace frozen Fogitos v5.
