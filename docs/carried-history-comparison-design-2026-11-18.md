# Retained versus rebuilt weighted hypotheses at the same clock

The completed sampler preserved its exact backlog and one in-flight draw but
rebuilt its collection of completed samples every turn. Its late predictions
failed qualification. The separately qualified history bank can now condition
completed weighted trajectories on subsequent private observations without
discarding their partially processed moves. This study tests whether that
retention is useful after charging its real cost.

The native library, frozen learned opponent prior, exact updater and its
endpoint-first schedule are identical in both arms. Each receives 35% of the
recorded Fogitos v5 turn allowance from an original 180+2 game. Both spend at
most 45% of that allowance on exact enumeration, at most another 45% on sampled
completion and retain 10% for aggregation and readout. Exact enumeration may
finish early. There is no draw-count target.

* Rebuilt aggregates only samples completed during the current turn. Its one
  unfinished sampling task and exact frontier survive between turns.
* Retained first conditions its saved completed trajectories, then uses any
  remaining sampling allowance for fresh draws. All particles retain their
  global unnormalized weight and original trial identity. Rejected trials stay
  in the denominator. Dead objects may be reclaimed; live or unfinished
  hypotheses are not pruned. New observations invalidate stale readout, not
  stored work. Even when exact enumeration finishes, available sample time may
  advance an existing bank for future turns; the forecast then uses exact mass.

The sampled cloud never gets added to exact mass. An exact completed belief is
preferred; otherwise the selected arm's current samples are used, falling back
to clearly labeled current partial-exact mass when none exist. Particles still
behind the current observation remain stored and are excluded from forecasts.
A bank with any pending member is not counted as supported, even if its current
subset looks confident. ESS describes sampling concentration, not correctness;
the bank's remaining weight is not a bound on the full posterior. Collection
stops on time, so fixed-count unbiasedness is not asserted.

The dataset is the complete metadata-sorted 24-game release-versus-Auxiliary
Recovery cell from the audited November 17 king-support cohort. We use the
frozen v5 player's private observations and own moves through ply 80. These
games are new to the weighted-inference series but are previously analyzed
development games, not untouched strength validation. The opponent models
predate the games and are not retrained. Forecast processes receive private
events and time allowances only; native search roots and referee positions are
opened by the reviewer after every forecast is sealed.

Use up to 24 disjoint four-logical-CPU lanes on Sketch5. Each child has a 4 GiB
address-space safeguard and 2 GiB measured service admission target, with a
256 MiB audit allowance for allocation/readout overshoot. Check memory every
50 ms during sampling. Store all admitted sample records and carried lineage
changes. Creating those records, conditioning, memory admission and readout
on every turn are charged; diagnostic JSON compression and disk I/O are excluded
equally in both arms. Full query projections are recorded every eight plies.
No source changes are made to the qualified inference binary.

Before histories, fresh exact/projection checks and four controller fixtures
verify carrying particles through a new observation under the actual clocked
controller. Fresh allocation-denial/resumption checks verify preserved work.
Post-seal review checks every recorded weight and lineage transition, every
query cloud against the reconstructed ledger, and independently replays the
first/last positive and first rejected fresh and carried paths on each turn.
All query positions must match the private view and legal action menu.

The gate requires clean provenance; p95 charged time at most 1.10 times the
allowance and maximum at most 1.50 for this inference diagnostic; memory inside
the declared margins; retained use and cross-observation updates in at least
four streams; current forecasts on at least 90% of native-live queries;
supported forecasts on at least 75%, including at least 50% of late queries;
and at least ten percentage points more supported coverage than rebuilt.
Supported means exact unresolved fraction at most 0.10, or current samples
with ESS at least eight (plus a fully caught-up retained bank).

Each stream must supply a supported comparison, with at least 20 hazardous
legal actions across four streams. Across all native-live queries, retained
hidden-piece Brier error must improve by at least 1% over recorded v5 roots,
with the seed-paired 95% improvement interval above zero. King-location error
must not worsen; geometric action-risk error may increase by at most 0.005.
The same hidden/king noninferiority and risk margin apply against rebuilt.
Missing predictions receive errors 2/2/1, respectively. Conditional results
cannot replace these aggregate gates. Geometric risk is not game value.

Infrastructure, clock-integrity or provenance faults stop admission and remain
recorded. No trace rerolls or replacements. A failed usefulness gate permits
analysis, not playing integration. A full pass permits a separately registered
strict-clock playing qualification and matches, not an automatic upload or
default change. Frozen v5 remains unchanged.

Protocol: `benchmarks/plans/sketch5-carried-history-comparison-2026-11-18-v1.json`.
Fresh diagnostic seeds: 131741001–006; sample/carry seeds start 131741500/600;
bootstrap seed 131741900. No game outcomes from this study exist at registration.
