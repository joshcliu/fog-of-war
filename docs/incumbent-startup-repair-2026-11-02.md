# Process-local startup repair — November 2, 2026

The requested 100-game confirmation of the unchanged 18.5/24 all-game resolving
Misty candidate failed before play. The frozen incumbent reached its native
Stockfish initialization deadline after 10.03 seconds. All provenance checks,
result-accounting regression tests and three host-readiness samples had passed.
One incumbent forfeit and zero played games remain recorded in
`results/sketch5-misty-resolve-confirmation-2026-11-02-v1`; no seeds were retried.

## Trace

A separately registered startup-only diagnostic used the unchanged incumbent
and Stockfish 14, with two controlled fake-engine fixtures and eight real starts.
The byte-preserving relay logged UCI before forwarding it and sampled only its
owned engine processes. Logging adds latency, so direct controls were included.
Both instrumentation fixtures passed. Five of eight real starts failed.

The trace showed slow replies to `uci` and `isready`; one first engine became
ready after 8.47 seconds and the second engine exceeded the overall referee
initialization allowance. Another first engine replied `uciok` only after 8.28
seconds and then hit its native 10-second deadline before `readyok`.

One stalled engine accumulated approximately 9.79 seconds of system CPU and
0.06 seconds of user CPU, while the main thread's scheduler wait was about
0.03 seconds. The global host counters increased by 1,746 compaction stalls and
1,746 compaction failures. These observations motivated a memory-allocation
hypothesis; global counters alone do not prove which process caused a stall.

## Paired intervention

Protocol: `benchmarks/plans/sketch5-incumbent-thp-startup-2026-11-02-v1.json`.
Eight default/off startup pairs alternated execution order. Four pairs included
the UCI relay and four were direct. Each pair used the same seed, side, unchanged
bot and engine. The intervention was Linux `PR_SET_THP_DISABLE` for our own
process tree, inherited across exec; no sysfs, host-wide or privileged setting
was changed. The existing launcher verifies the process policy before exec.

| Startup condition | Failures | Median elapsed | Maximum elapsed |
| --- | ---: | ---: | ---: |
| Default | 4/8 | 10.107 s | 13.376 s |
| Process-local THP disabled | 0/8 | 0.390 s | 0.460 s |

The preregistered gate required at least two control failures, no treatment
failures, all treatment starts within two seconds, and treatment median at most
half the control median. Every condition passed. Pair identities, commands,
timings, counts and instrumentation were checked after terminal status and fetch.
This is startup-reliability evidence on the current host, not a playing-strength
result or a guarantee of zero future failures.

## Fresh game cohort

`sketch5-misty-resolve-confirmation-thp-v1` runs eight fresh 30+0.5 safety games,
then 100 fresh 180+2 confirmation games only if safety is clean. Safety seeds are
1591101–1591104, confirmation seeds 1592101–1592150, both colors. The existing
source and compute locks, CPU affinity and memory limits remain unchanged.

The original match builder and both bots are untouched. A verified process-local
launcher applies THP-off to the referee and both bot process trees. No engine
options, policy flags, roots, search ceilings, belief limits, binary or model
change. The environmental adjustment is recorded explicitly: do not pool these
scores with the prior default-THP screen or claim that any score difference was
caused by the memory policy. Fresh safety catches behavior/timing issues that
startup-only tests cannot.

Confirmation still requires all 100 games, at least 60 points, a paired 95%
interval lower bound above 50%, zero forfeits on either side and clean audits.
No automatic default promotion. A failure stops for review and remains counted;
there are no warmup startups, retries or substitutions. The exact 20/24 goal
remains separate; no favorable 24-game window is selected from the 100 games.

## Independent safety audit, 18:38 UTC

All eight safety games completed at 4.5/8 (4W/1D/3L), without forfeits or recorded
clock/resource errors. The immutable successful-game snapshot contains all eight
declared seed/color slots. Independent review checked exact commands, actual
initialization handshakes, private inputs, all 282 candidate decisions, and both
game clocks. All 16 bot initializations took 264–1,264 ms. The largest internal
decision overrun was negative: even the closest decision finished 18.9 ms before
its allowance. Seventeen short-clock emergency decisions remain counted.

The first audit attempt recomputed a nanosecond-level budget comparison using
six-decimal replay-frame clocks, creating 250 tiny discrepancies. The referee
explicitly rounds frame clocks in `vendor/mit-starter/referee.py:153`; wire
prompts retain more precision. The corrected auditor requires telemetry to equal
the actual wire prompt and recomputes the original formula from that prompt,
keeping its one-nanosecond tolerance. Maximum observed frame rounding was
0.496 microseconds. This is an audit-input correction, not a candidate fix,
changed timing rule, or cohort retry. The initial discrepancy report is preserved.

- Auditor: `benchmarks/misty_confirmation_snapshot_audit.py`.
- Initial report: `results/misty-resolve-confirmation-thp-review-2026-11-02/safety-audit-initial-discrepancies.json`.
- Passing safety report: `results/misty-resolve-confirmation-thp-review-2026-11-02/safety-audit-wire-clocks.json`.

The snapshot omits the full all-attempt ledger, raw opponent telemetry and THP
launcher records, which still need the terminal canonical audit. No normal-clock
confirmation decision was used for tuning. At 18:38 UTC confirmation was live
at 2/3 points (2W/1L), zero failures; no strength conclusion follows yet.

## Later host-admission stop

The worker stopped at 19:20 UTC while waiting to admit confirmation game
1592106 White. Terminal status and process absence were verified after SSH
reconnection at 21:08 UTC. There were 11 clean normal-clock games (9W/2L),
355 candidate decisions, zero emergency moves and no game failures. All eight
safety games also remain recorded. The next match folder does not exist: the
12th normal-clock game was never attempted.

The stop was the existing 15-minute readiness deadline. Its 44 samples failed
to achieve three consecutive acceptable readings; the saved samples were
independently recomputed. At 21:10 a new read-only resource sample still showed
memory-full pressure 5.89%, above the match gate's 0.5%. Startup handling worked
through the played games; that does not make memory contention harmless or
authorize relaxing the gate.

The completed records were fetched canonically and independently checked against
raw candidate/opponent telemetry, clocks, private inputs, commands, THP launchers,
attempt order and all 20 admission records. The passing audit is
`results/misty-resolve-confirmation-thp-review-2026-11-02/stopped-cohort-audit-v2.json`.
An earlier audit attempt incorrectly equated the candidate-file subset with the
whole execution-protocol manifest; both original reports remain preserved.
The corrected check verifies candidate files against the frozen parent protocol
and separately rehashes every locally available execution-protocol file.

The 9/11 result is incomplete and cannot advance the bot. The registered stopping
rule requires review and a fresh protocol/seeds for a corrected experiment;
there has been no silent restart, seed substitution, threshold change or promotion.
The separately registered search diagnostic may proceed under its own compute
lock while a match-capable resource window is unavailable. Its results cannot
be pooled into playing-strength scores.
