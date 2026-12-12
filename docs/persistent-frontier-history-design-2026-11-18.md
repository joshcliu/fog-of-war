# Test persistent completions on real private histories

The mechanics qualification passed, but it did not demonstrate useful inference
on game-scale histories. This study compares two controllers around the exact
same frozen native component, learned opponent model and memory limits.

The control spends its service time on preserved exact enumeration. The
candidate gives half that service allowance to enumeration and the remainder
to observation-conditioned completion of sampled prefixes. A selected task can
continue across later observations and parent normalization. There is no fixed
draw count; it works until the deadline. When the exact parent finishes, use
its full current distribution rather than spending time sampling it.

Completed sample weights target the whole compatible distribution, so they
must not be added to already-enumerated mass. The readout uses stable global
log weights to aggregate samples. If no sample survives, the output is explicitly
marked as partial exact support, with its unresolved-mass bound. Samples from
an old endpoint cannot be returned as current. The controller preserves the
parent's unresolved alternatives and one unfinished sampled path; it is not
a particle filter carrying a bank of previously published samples forward.
Published query samples remain archived evidence of their original endpoint.

## Data and budget

Use all 24 normal-clock `rerank/frozen` games in the King Support Package2
cohort, selecting the frozen-v5 seat in both colors by metadata. These streams
are new to the weighted-frontier/completion qualification series. They have
been examined for other gameplay questions, so this is development inference
qualification, not an untouched strength confirmation. No model is trained or
selected in this study; both frozen models predate the source games.

Forecast workers receive only private observations, recorded own moves, the
known initial position and 35% of the original recorded total turn allowance.
The original clocks were 180+2. Process every turn through ply 80, charging
appends, exact service, sampler indexing and work, aggregation, bookkeeping and
readout. Reserve 10% for readout in both arms. There is no new extra turn budget
for the candidate. Evidence serialization is outside inference time on both
sides and supplies no feedback. Query forecasts are sealed every eight plies
before any referee board or original bot roots are opened for scoring.

The job runs 48 filters on up to 24 disjoint four-logical-CPU lanes. Each process
has a 4 GiB limit; exact allocation targets 2 GiB with the previously qualified
memory admission rule. Sampler/index memory is measured in the same process;
the declared peak allowance is 2 GiB plus 256 MiB. Source and compute locks apply.
The frozen native library is copied byte-for-byte, not rebuilt with new flags.

## Advance only on the registered result

Require p95 charged time at most 1.10 times allowance and maximum at most 1.50,
clean memory/provenance checks, current forecasts on at least 90% of native-live
queries, supported forecasts on at least 75%, and late support on at least 50%.
Supported coverage must exceed the control by 10 percentage points. For this
pilot, support means an exact unresolved bound no larger than 0.10, or sample
ESS at least 8. ESS is a sample-size diagnostic, not a correctness guarantee.

All 24 streams must contribute supported comparisons. Across **all** native-live
queries, hidden-piece Brier must improve by at least 1%, its seed-paired 95%
interval must exclude zero improvement, king Brier must not worsen, and geometric
all-action king-exposure Brier may increase by at most 0.005. Missing forecasts
receive declared maximal losses of 2, 2 and 1 respectively; dropping difficult
queries cannot improve the main score. Hazard coverage and mechanism gates are
specified in the protocol. No independent strength claim follows from these
forecast scores.

Every query sample's scale arithmetic and projected mass is checked. A fixed
selection—first positive, last positive and first zero-weight sample per query—
is independently replayed using Python rules and the frozen prior. Exhaustively
recomputing the full posterior at game scale is not feasible; source partition
correctness is supported by the prior exact small-case qualification.

Failing a gate preserves the evidence and does not launch games. A full pass
permits a separately registered playing integration. All previous failed
qualifications and the selected submission remain unchanged.

Protocol: `benchmarks/plans/sketch5-persistent-bridge-histories-2026-11-18-v2.json`.
V1 stopped during input checking before any build, preflight or forecast because
an older cohort audit existed only locally. V2 supplies the same audit bytes as
an explicit input, keeps the unplayed roster/controller/native binary unchanged,
and registers fresh diagnostic seeds. The failure is preserved in
`results/local-persistent-history-dispatch-failure-2026-11-18-v1.json`.
Source audit: `results/local-persistent-history-source-audit-2026-11-18-v1.json`.
