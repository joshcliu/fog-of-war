# State-consistent private continuations

The native checkpoint foundation restores the exact retained belief, including
its interrupted enumeration. A controller also carries Python RNG state, private
history, blueprint values and ordered evaluator caches. Stockfish keeps internal
search state between queries. A fresh evaluator therefore is not assumed to be
equivalent to the one that made the recorded decision.

This qualification adds an explicit private-state serializer and records completed
Stockfish queries. A fresh independent actor restores the native belief and Python
state and replays the ordered UCI queries into a fresh single-thread evaluator.
Every returned score/PV must match before any continuation is accepted. No pickle,
OS process fork, shared pipes, hidden referee positions or native process memory
dump is used. This does not claim byte-identical Stockfish internals.

Frozen v5 starts a fresh search tree each decision. Only that configuration is
supported: tree carryover, policies/book, clock-adaptive strategy and open telemetry
are rejected. The completed previous tree and diagnostic last solution are dropped;
the actual RNG, blueprint, counters, private history and LRU caches are preserved.
The query trace begins before the actor's first search. Pending, stopped, drained,
restarted or failed evaluator streams fail qualification rather than being silently
reset. Between-turn deadline-reader wall timestamps are freshly armed by each query.

## Registered comparison

Six unused cached public-game families are selected by a seeded hash ordering,
without inspecting outcomes, at plies 24/25/40/41/60/61. Exclude all teacher-model
families and all prior protocol case families. Both teams already passed the saved
top-20 eligibility audit. No additional public downloads are required.

Each case reconstructs the player's private history off clock and compares an
unrecorded original decision with the query-recording version, at 128 iterations
and a 20-second allowance. Both bypass the optional raw material/catastrophe guards,
as in the previous fixed-work audit; the production king guard remains enabled.
This is an explicitly altered diagnostic configuration, not a live-game fidelity
or arena-strength test. The post-decision state is checkpointed, then restored in
two actors: ordered-query replay, and an intentional cold-evaluator control with
the same Python caches/state but no query replay.

The referee applies the original move and a seeded uniformly random legal opponent
move. It sends only the resulting two private observations to each actor. Belief
updates complete off clock (120-second cap), removing timing-dependent partial
progress. Original and restored actors must have identical belief bytes, private
legal moves, sampled roots, solved policy, historical values, committed action,
RNG state and cumulative UCI query records. Repeat for at most two follow-up
decisions. The cold control is evaluated only at the first follow-up and is
descriptive: equality or disagreement is not a pass/fail requirement.

Terminal cases and empty beliefs remain recorded; no replacement cases. All
performed comparisons must pass, at least four families must have a usable
follow-up, and at least six follow-up decisions must match. Any timeout, malformed
state, query mismatch, integrity error, unexpected state type or source change
fails this version. No automatic training or strength games follow.

## Resources and evidence

Use the already qualified Linux checkpoint native artifact with all its recorded
hashes, frozen v5 payload and Python runtime. Six disjoint four-logical-CPU lanes,
two admitted startups, up to three concurrent actors per lane, 8 GiB per case,
64 GiB aggregate watchdog, 900 seconds per case and 3,600 seconds overall. No GPU
is needed. Source/compute locks remain held by the parent supervisor. All actor
requests/responses, serialized states, evaluator query records, referee-only
transitions, source/runtime hashes, process exits and resource measurements persist.

A pass qualifies only completed-query, fixed-work diagnostic continuation from
the tested frozen configuration. It does not solve interrupted Stockfish replay,
all possible controller states, general resumable search, or belief exhaustion.
Fresh state-consistent action-outcome experiments require their own protocol.
