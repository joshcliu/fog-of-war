# Memory-growth qualification and initialization repair

The measured-memory candidate was implemented and qualified, but its first game
cohort failed the short-clock safety gate. Frozen v5 is unchanged. The successor
changes initialization as well as memory admission; it is a separate experiment.

## Closed evidence

The V3 qualification completed 36 private-history decisions and the standalone
wire check. Its final report glob mixed slot-admission logs with wire stage logs,
so the supervisor failed after all decisions had finished. A separate read-only
review checked the original evidence without rerunning any decision:
`results/local-memory-growth-qualification-review-2026-11-18-v1.json`.
Original/off/on fixed-work parity, forced memory pressure, critical publication
and interrupted-evaluation checks passed. The standalone decision grew to 21,033
nodes and completed 711 solver passes in 4.46 seconds. This establishes mechanics,
not strength.

The subsequent eight 30+0.5 safety games all finished by king capture, with zero
actual forfeits. Memory Growth scored 2/4 against Growth RC3 and 0/4 against v5.
Two games failed their decision audit, so none of the 48 normal-clock games ran.
Those normal seeds are retired with that failed protocol, not silently reused.
See `results/local-memory-growth-safety-review-2026-11-18-v1.json`.

These failures are real missing-policy events, not an obsolete audit contract:

* Candidate, safety-frozen-131818401-black, ply39: 7,123 current boards,
  120 atomic expansions, no completed solver policy, Stockfish deadline,
  emergency b8a8 in 0.717 seconds of a 0.797-second allowance.
* Parent, safety-parent-131818401-white, ply27: 106 current boards,
  106 atomic expansions, no completed solver policy, whole-search deadline,
  emergency a6a5 in 0.685 seconds of a 0.759-second allowance.

The initializer evaluated all roots before its first solver pass. Completed
root expansions therefore could not yet provide the saved checked decision that
later interruptions preserve. Merely increasing the node or memory limit does
not repair this sequencing.

Across 255 candidate decisions, 247 had a checked policy. Seven other emergencies
had zero current boards; those are a separate belief problem. Memory admission
never froze growth; sampled peak RSS was 153.63 MiB and the largest tree had 7,122
nodes. Short clocks did not exercise the larger-tree benefit.

## Repair under qualification

`benchmarks/compiled_reach/bootstrap_growth.py` adds a default-off bounded root
initializer. It spends at most half the actual remaining search allowance on
Stockfish root evaluations. Completed evaluations stay intact. An unfinished
evaluation is cancelled through the existing UCI stop/drain mechanism, and that
root and remaining roots receive the existing material leaf values and exact
terminal values. All sampled roots remain represented, in their original order.
Atomic expansion and seeding happen outside the optional evaluation deadline,
under the ordinary hard deadline. Unrelated exceptions and dead engines remain
failures. No partial Stockfish scores are accepted.

This leaves time for a complete equilibrium pass and the existing current-history
king check, then the ordinary deadline-driven growing search continues. It is
not a guarantee against arbitrary host stalls. Material-seeded values can change
play and are explicitly logged; they are not presented as completed Stockfish
evaluations or as a new belief distribution.

The candidate, Fogitos Memory Growth 128 RC2, retains memory admission. Its
comparator, Fogitos Bounded Initialization 128 RC1, receives the same initialization
repair but keeps Growth RC3's node ceiling. Their native solver and Stockfish
binaries are unchanged. This isolates the memory-limit change in their direct
comparison. The frozen v5 comparison tests the full combined candidate.

Protocol: `benchmarks/plans/sketch5-bootstrap-growth-qualify-2026-11-18-v1.json`.
Forty-eight checks cover two observed failure histories and two hash-selected
private histories. Original/off parity, candidate/comparator parity, synthetic
initial-evaluation expiry versus material-only initialization, actual short-clock
decisions, later interruption and memory-pressure publication must pass. Prefix
reconstruction is off-clock here, so fresh live safety games remain mandatory.
Four disjoint diagnostic lanes share one startup slot. Fresh game seeds are
131819001–002 for eight safety games and 131819101–112 for 24 normal games against
each opponent. Complete both cells; require at least 15/24 in each and clean
technical checks. No automatic confirmation, default change or upload.

## Other limits worth investigating

The companion `memory-growth-and-v5-audit-2026-11-18.md` specifies two independent
next experiments: measure and decouple whole-tree solver work from expansion;
and test whether bounded leaf-value saturation harms material conversion.
Neither has been implemented or launched. Their diagnostic triggers and controls
must pass before allocating game batches.

The limits have different meanings. The 128-root choice approximates the belief;
the larger private-belief cap limits history coverage; byte limits protect the
process; publication reserves protect the game clock. Removing a tree-count cap
does not remove those other approximations or make more search automatically
stronger. Preserve this separation when interpreting the new scores.
