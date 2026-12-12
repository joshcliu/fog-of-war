# Private-suffix witness feasibility

The assembled submission remains the byte-identical combined release described
in [the composition report](submission-composition-2026-11-13.md). This is a
separate native diagnostic, not an added release feature or a full-game test.

The fresh population loss `population-misty-resolve-101220101-black` ended with
eight published boards, none containing the decisive hidden rook attack. The
belief had previously been truncated. The queue retains only a bounded number
of intermediate continuations, so a valid ancestral path can disappear before
later observations would have distinguished it from the alternatives.

An earlier November 3 design proposed traversing entire already-known private
suffixes without evicting intermediate states. It had not been implemented.
This prototype follows that mechanism: 64 resumable ancestor lanes, depth-first
continuation within each lane, and 32 work units per service. Each returned
current board has an explicit legal move sequence from a complete earlier
checkpoint. Only terminal endpoints are deduplicated. No referee state, actual
opponent actions, learned proposals or evaluator scores guide traversal.

This differs from the failed larger queue, own-event fusion, and restart-based
recovery studies. Those still retained or reconstructed broad intermediate
frontiers. It does **not** eliminate exponential replay cost: repeated paths can
transpose and be explored again, and the first witnesses have a biased
distribution. They cannot be called uniform posterior samples.

## Registered experiment

Protocol: `benchmarks/plans/sketch5-suffix-witness-2026-11-13-v1.json`.
Job/output: `sketch5-suffix-witness-2026-11-13-v1`.

- Build an isolated native API; preserve the playing enumerator byte-for-byte.
- Compare 16 small exact support sets against the independent course referee
  and unchanged bounded enumerator. Check one-unit versus long-slice resumes,
  zero-time behavior, immutable observation ledger and every returned witness.
- Privately reconstruct three complete, untruncated ancestral checkpoints.
  Compare the existing bounded queue with trajectory traversal, both supplied
  the entire known observation suffix and the same recorded own actions.
- Each arm gets at most eight resumable one-second calls, two million scheduler
  work units, and stops at 32 endpoints or completion. Work units differ between
  algorithms; elapsed work is reported, not described as equal node compute.
- Preparation is outside the feasibility timer and separately measured. The
  checkpoint reconstruction has a 120-second / 262,144-world bound. Three
  comparisons run in parallel on disjoint four-logical-CPU lanes, with per-worker
  8 GiB RSS and an aggregate watchdog. No GPU or Stockfish is used.

The first case is the inspected loss, from ply 15 to 29. The other two are the
first-seed Black games against auxiliary recovery and Idle Budget, from ply
17/21 to 31. These are reused development histories, not held-out strength
evidence. There are no replacement cases, rerolls or automatic games.

A mechanism pass requires all correctness checks and at least one case where
the candidate finds 32 valid endpoints while the matched queue publishes fewer,
including at least one endpoint absent from that queue's publication. Such a
pass would justify further qualification only. It does not establish true-state
coverage, posterior quality, persistence after another observation, affordable
online checkpoint preparation or improved play.

V1 built successfully in about 32 seconds, then stopped before its first contract
comparison: the harness passed a move as a Python list, but the native binding
requires a tuple. The failed output and original files are preserved. No private
feasibility comparisons or games ran in V1.

V2 also built, then exposed an oracle representation mismatch: the candidate and
unchanged queue both returned the same 20 boards, while the Python oracle kept
inactive en-passant FEN fields after double pawn pushes. V3 canonicalizes only
such inactive fields using pseudo-legal en-passant semantics, preserving rights
even when capturing would leave the king attacked. The known failed seed is an
explicit regression; new contract/comparison seeds were registered separately.
All three versions use the identical native traversal. Both failed attempts and
the focused counterexample review are preserved.

## Completed V3 result

Protocol/output: `sketch5-suffix-witness-2026-11-13-v3`. Supervisor 1455361
completed and was verified absent. Build, 16 fresh exact-support cases plus 16
known-failure regression cases, and all three comparisons passed integrity.
There were 576 small-case independent witness replays, including both slice sizes.
The independent closing reviewer checked all 40 development suffix witnesses,
rejected an intentionally corrupted move, rehashed 50 available source/input
pins, and checked the 56-entry remote pre/post identity receipt.

| Development history | Cold queue endpoints | Witness endpoints | Distinct piece placements | Witness traversal time |
| --- | ---: | ---: | ---: | ---: |
| Resolve Black, ply 29 | 0 | 7 | 6 | 1.014 s |
| Auxiliary Black, ply 31 | 0 | 32 | 29 | 0.238 s |
| Idle Black, ply 31 | 0 | 1 | 1 | 0.979 s |

The middle case passes the registered mechanism criterion. The other two hit
the two-million-work-unit ceiling without reaching 32 witnesses. The queue
also hit that ceiling, in 1.110, 0.539 and 1.373 seconds respectively, with
pending work still present. These are work-limited feasibility results under
the declared wall ceilings, not eight seconds used by every arm.

Privately rebuilding the exact checkpoints took 0.243, 0.053 and 0.146 seconds;
candidate construction took a further 0.244, 0.041 and 0.101 seconds. Those costs
were outside the traversal timer and must be budgeted by any future controller.
They do not establish arena latency or justify free background work.

**The zero queue counts are cold checkpoint comparisons, not the original live
beliefs.** The original games had 8, 266 and 7 current worlds respectively.
The new method supplies five placements absent from the original complete
eight-board set in the first case, but it still does not represent the decisive
rook attack. In the middle case it includes the actual placement, absent from
the original 32 sampled roots; we cannot infer it was absent from all 266 live
worlds. The last case adds no placement beyond the original complete set and
misses the actual placement that the original set contained.

No returned witness in these three cases exposes an immediate king capture
after the recorded historical action. More witnesses therefore do not yet fix
the motivating loss. Only one seed per case was tested. The method is biased,
and using its first endpoints as posterior samples would be unjustified.

Keep this as an isolated feasibility checkpoint. A successor would need fresh
private histories, full on-clock checkpoint/replay accounting, current-endpoint
survival after additional observations, and a carefully specified role for the
biased witnesses before any game screen. There is no controller integration,
default change, automatic game launch or submission change.

Evidence: `results/sketch5-suffix-witness-2026-11-13-v3/gate.json`,
`results/local-suffix-witness-review-2026-11-13-v1/review.json`, and
`results/local-suffix-witness-review-2026-11-13-v1/historical-support-context.json`.
