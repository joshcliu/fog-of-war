# Controller continuation checkpoint results

V3 completed on Sketch5 at 12:32:45 UTC and passed the independent fetched-data
audit. All six fresh private contexts reconstructed and passed observer parity.
Five contexts allowed nine total follow-up decisions before termination; all
nine restored decisions exactly matched the live original in retained belief,
sampled roots, solved policy, historical values, final move, RNG state and
cumulative evaluator query stream. The sixth ended immediately with a king
capturable result after the original move; it remains included.

This is a fixed-work diagnostic with raw material/catastrophe guards bypassed
equally, not a production strength result. It does not establish top-five play
or justify a default change. There were no games in a strength screen, no model
training, no additional public downloads and no arena upload.

## What changed our understanding

Stockfish's persistent internal state matters even at depth one. Recreating the
same private belief, Python RNG and Python evaluator caches while starting a cold
Stockfish process changed action values in all five usable controls. It changed
the solved policy in four and the actual move in one: in the white continuation
of cached game `67fj1d38` at ply 62, the live/restored bot chose `a1b1`, whereas
the cold control chose `a1c1`. Both had identical sampled roots. This comparison
does not establish which move is better; it demonstrates that a cold reset
changes the policy whose outcome we would be measuring.

Replaying the ordered completed UCI commands reproduced every recorded query
result and preserved all nine subsequent decisions. Initial checkpoints replayed
95–191 queries in 0.073–0.290 seconds. Full saved state occupied 0.34–0.71 MB in
these six contexts, which held 20–2,076 worlds. These timings do not establish
large-history cost or production-cap whole-controller latency.

The study used six disjoint four-logical-CPU lanes and two startup slots. The
study took 17.47 seconds; the supervisor, including setup/cleanup, took 21.04
seconds with 2.49 GiB peak aggregate RSS. All 71 source and 1,288 runtime/input
pins remained unchanged; 1,169 locally available pins were independently checked.
The independent audit decoded each native checkpoint, checked every retained
world against visible private facts, verified event digests and private-only RPC
inputs, and recomputed every comparison from raw actor responses. Supervisor
1945933 was verified absent at 12:33:39 UTC.

## Preserved failed versions

- V1 stopped five cases on an incorrect assertion that frozen v5 had no policy
  objects. Its OpeningBook was still loaded. The sixth case had empty belief.
  No restored-controller comparison ran. V2 explicitly serialized and checked
  the exact pinned opening book; it did not disable it.
- V2 passed seven follow-ups in four cases, but two initial observer comparisons
  failed on native checkpoint bytes. Passive comparison found that only scheduling
  counters differed: the production 5ms update slices stopped at different work
  boundaries. Moves, roots, policies, values and RNG matched. V3 changed off-clock
  qualification updates to fixed 4,096-item work chunks, retaining the same global
  120-second allowance and exact-byte gate. V2 remains failed, not retroactively
  relabeled or pooled with V3.

All versions, sources, seeds and failures remain preserved. No case was rerolled.

## Limits and next experiment

The supported snapshot is a between-decision fresh-tree controller with complete,
single-thread Stockfish query history. Interrupted, drained, restarted or failed
query histories remain unsupported and fail explicitly. No claim is made about
byte-identical evaluator process memory or arbitrary controller configurations.
The original native checkpoint separately supports interrupted belief updates;
this whole-controller qualification used completed off-clock updates.

The next bounded study should collect on-policy states with both players' private
controllers available, then compare the actual solved policy's proposed action
against a legal alternative through paired continuations. Preserve both private
states and evaluator histories, and distinguish these policy outcomes from
historical score-table values. Register eligibility, opponents, budgets, branching,
fresh seeds and analysis before collection. Do not train or promote from this
checkpoint qualification alone. No next study is registered or launched yet.

Evidence: `benchmarks/plans/sketch5-controller-checkpoint-2026-11-12-v3.json`,
`results/sketch5-controller-checkpoint-2026-11-12-v3`, and
`results/controller-checkpoint-review-2026-11-12-v3.json`.
