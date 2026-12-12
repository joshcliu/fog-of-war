# Paired action-ranking continuations

This study estimates whether frozen v5's recorded action ranking predicts
outcomes under its own continuation policy. It is a development diagnostic,
not a strength match or training gate for a learned evaluator.

The earlier continuation pilot had only two seeds per action;12of16branches
changed outcomes across those seeds. The latest saved-tree diagnostic found
small within-model gaps and identical current/best-response top actions under
uniform weights in8/8positions. Neither establishes that the modeled leaf values
rank real continuations correctly. This study increases repeated paired outcomes
and includes decisions with both small and large recorded score differences.

## Parents and prospective choices

Use the **frozen v5 opponent** from the first eight ordinal balanced pairs in the
completed, audited monotonic-guard V2 screen (seeds95710001–95710008). For pairs1–3
take its first decision at/after ply24; for pairs4–5 use ply40; for pairs6–8 use
ply60. Selection does not use outcomes, material loss, score gaps or guard changes.
One game in pair6 ended before the cutoff and is recorded as ineligible without
replacement. The remaining15parents comprise eight families and both colors.
All are now development data, never later confirmation or held-out test examples.

At each parent compare its recorded final move with the highest-scored other
**privately legal** action in its saved `kingGuard.values` table. This table is
the actor's original published historical search value, not referee analysis.
Tie-break alternatives lexicographically. Freeze the full table, legal set,
both private transcripts and hashes before execution. The original outcome is
not a continuation label and does not select either move.

Eight fresh paired seeds per parent/action produce240continuations. Both branches
of a seed use identical player seeds, actual board/history and starting clocks;
actions may then induce different sampled roots and histories. This is paired
randomness, not a promise that every subsequent random draw remains coupled.
No seed is rerun or dropped based on the result.

## Actor and referee separation

Reuse the exact qualified `continuation_value/actor_v3.py` and `worker_v3.py`
with the frozen Linux v5 payload. Each actor receives only its chronological
observations and own actions. The referee alone reads the parent replay and
reconstructs its real board, move stack, repetition counters and clocks. Restore
both actors cold, off clock, under the existing120-second allowance. This does
not recreate the original live search tree or belief sampling state.

The forced branch move costs zero and receives the normal2-second increment,
equally for both branches. Then both unchanged v5 actors play under inherited
180+2 clocks with all normal production guards. Terminal king capture conditions,
repetition and halfmove rules are unchanged. Absolute ply800 is censoring,
reported as unknown rather than a draw. Actor, transport, clock and integrity
errors remain failures and stop new admissions; running work is retained.

All15parents first pass the already qualified two-reconstruction fixed16-iteration
test for both private streams, legal actions, raw search parity and clocks. Timed
optional-guard interruption is recorded, not mistaken for raw-search divergence.
Run the existing startup concurrency/failure-release and terminal-rule contracts.
Only a complete qualification pass permits any continuation.

## Resources and identity

Plan `benchmarks/plans/sketch5-paired-actions-2026-11-12-v1.json`, output
`results/sketch5-paired-actions-2026-11-12-v1`. Sketch5 only. Up to48disjoint
four-logical-CPU lanes, reduced by measured available memory and physical topology;
two startup slots,8GiB per worker and64GiB aggregate RSS limits,32GiB host reserve.
No GPU is useful for these frozen CPU actors. Existing source/compute locks apply.
Qualification600s per worker, continuation3600s, study14400s. Record actual lane
allocation, load, clocks, completed work and every failure; never silently change
the protocol. All sources, replay/metrics inputs, payload and interpreter hashes
are checked before and after. The new supervisor provides process-tree RSS/wall
limits and cleanup; it changes no actor behavior.

## Audit, analysis and stopping rule

Independently reconstruct all replay boards, private RPC streams, clocks and
terminal reasons. Verify branch reconstruction and identical initial transcripts
across paired seeds/actions, action selection, unique tasks, affinity, startup
serialization and unchanged artifacts. Require complete15-parent qualification
and all240attempted continuations with no infrastructure/clock/provenance failures
for an engineering pass. Retain censored outcomes explicitly; never exclude them
to improve agreement. No automatic candidate, model fit or playing screen follows.

For each parent report points per action, the eight paired differences, mean
difference, descriptive paired95%bootstrap interval (fixed20,000resamples), and
agreement with the recorded score ordering. Also compare rankings in the first
and second four seeds. A tied observed mean is not correct or incorrect ranking.
For any censoring, report worst/best outcome bounds and do not calculate an
uncensored-only ranking. Across parents, bootstrap whole eight-family groups,
retaining both colors together; report how much this small development sample
can and cannot say. Do not fish for another action, timing setting or leaf depth.

These are outcomes against one fixed continuation policy from one actual hidden
world per parent. They are not minimax values, equilibrium labels, posterior
averages over the whole belief or proof that a different action was objectively
better. Any future learned ranking model needs a larger, independently grouped
collection and a separately registered held-out prediction and latency gate.
All previous failed model gates remain failed. Defaults and arena submission
remain unchanged; no new public downloads are needed.
