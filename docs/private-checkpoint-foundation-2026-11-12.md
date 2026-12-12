# Exact private belief and policy records

The paired action study found that six continuations began with an empty
cold-reconstructed belief. Its largest historical-score reversal was already
avoided by the original solved policy. Increasing that dataset would mix
different private decision states and different meanings of action value.

This foundation adds an opt-in, versioned export/restore API to the **exact
released Fogitos v5 native belief implementation**. It saves retained outputs,
pending position/event pairs and successor cursors, private events, retention
seed, FIFO tickets, transfer phase, counters and coverage flags. Redundant
ordering indexes are rebuilt and checked. The release and ordinary execution
path remain unchanged. The binary format includes corruption detection; files
also carry SHA256 and pinned source/library provenance. It is trusted research
data, not an authenticated interchange format.

This is a belief checkpoint, **not a whole-controller checkpoint**. Stockfish,
blueprint, equilibrium state and controller RNG cannot be inferred from it.
No process forking or shared evaluator pipes are used. A post-decision observer
separately records the actual solved root policy, final committed action,
historical values, current child values, last-pass root weights and private
features. These quantities remain separately named; weights are not asserted
to be a calibrated posterior and historical values are not action-value labels.

Before execution, register six fresh, outcome-blind cached top-20 private
prefixes at plies 24/25/40/41/60/61. Exclude all public teacher families and all
families named in previous case protocols. Both colors are covered. The private
actor receives only observations and its recorded own moves; replay outcomes
and referee boards are not inputs. These prefixes prepare a new decision; they
do not recreate the historical actor's original search state.

Run on Sketch5 under source/compute locks, at most six disjoint four-logical-CPU
lanes, two admitted Stockfish startups, 4 GiB per worker and 64 GiB aggregate,
no GPUs. Build separate unmodified-parent and API-enabled release libraries.
The study wall limit is one hour, each child ten minutes, prefix preparation
120 seconds, fixed-work search 128 iterations with a diagnostic 20-second
allowance. These are qualification budgets, not arena timing or strength games.

Gates, fixed before tests:

1. Frozen release, rebuilt parent and API-disabled candidate have identical
   native solver fingerprints.
2. Empty, singleton, 32-world, full 262,144-world and truncated beliefs survive
   exact byte round trips, with raw castling/EP fields and clocks preserved.
   Each full export/import takes no more than five seconds for offline use.
   Truncation, corrupt bytes, bad versions and invalid capacities are rejected.
3. Every private stream exercises transfer and unfinished successor enumeration
   at caps 32 and 262,144. Original and restored states stay byte-identical under
   matched single-work-item advancement. Advancing a clone cannot alter its
   source. No new sampling/replay is performed during restoration.
4. Parent, API-off and restored/observed candidates have identical fixed-work
   roots, policy, values, RNG and chosen move on every available context; at
   least four of six must have usable belief. Empty cases remain reported.
   Optional timed material/catastrophe guards are bypassed in every arm solely
   to isolate fixed-work parity; the ordinary king guard is unchanged.
5. Exported policy equals the native solver's actual root policy; the observer
   leaves the search fingerprint unchanged. Independently decode checkpoints
   and verify private-event digests and saved-tree probabilities after fetching.
6. All source, library and runtime pins remain fixed. Any integrity, build,
   clock or infrastructure failure stops this version, with evidence preserved.

Passing admits the API for later collection design. It does not admit training,
a playing candidate, strength games, a default change or arena upload. The next
research question is how to use exact private states for better action evaluation
and search, rather than distilling a historical score table.
