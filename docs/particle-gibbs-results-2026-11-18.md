# Complete-history rejuvenation works mechanically, but does not qualify

The Sketch5 experiment completed all 128 chains across 16 archived positions and
all 16 independent paired audits. It passed correctness, clocks and memory, but
failed its registered endpoint-diversity improvement gate. No strength games or
playing integration were launched; frozen Fogitos v5 remains selected.

The isolated implementation is in `research/particle_gibbs.py`. It compares
ordinary Particle Gibbs with a full-suffix Metropolis ancestor update. Both use
16 particles, four chains per position, three seconds per chain, and the same
locked initial valid history. The private inputs include every observation and
recorded own move. All outputs were sealed before referee boards were read.

| Measurement | Ordinary PG | Ancestor update |
|---|---:|---:|
| Completed selected histories, including repeats | 5,085 | 3,865 |
| Mean distinct piece placements per query | 112.88 | 113.94 |
| Mean distinct action histories per query | 137.44 | 140.81 |
| Queries with a changed earlier history | 14/16 | 15/16 |
| Hidden-square Brier, lower is better | 0.49560 | 0.48216 |
| Occupied-hidden-square Brier | 0.61148 | 0.59051 |
| King-location Brier | 1.40798 | 1.35875 |
| Fewest completed sweeps in any chain | 28 | 22 |
| Longest chain, seconds | 3.0011 | 3.0009 |

The new method accepted 5,796 changes of ancestor. It reduced hidden-square error
by about 2.7%, but distinct endpoint count increased only 0.94%, below the required
25%. Full-suffix checking cost about 24% of completed sweeps. All other registered
gates passed, including a gain over the initial single-path prediction (Brier
0.80386). The archived original 64-history populations scored 0.49856; that is a
descriptive comparison to earlier computation, not a newly matched control.

These are finite, correlated chains initialized from an approximate sampler.
Even with an invariant transition kernel, neither convergence nor unbiased
deadline-limited forecasts is established. The target prior chooses hidden legal
moves uniformly; it is not a learned model of how these opponents play. Eligible
cases were all 16 ply-16/24 positions with an existing complete native sample;
eight other positions lacked a valid reference and were excluded before running.
No claim about late-game coverage or recovery from zero histories follows.

## Concrete histories

* **Auxiliary game 101220003, Black, ply 16 (case 3).** The candidate increased
  distinct placements from 74 to 104 and improved hidden-square Brier from
  0.5739 to 0.4886. Nevertheless, White's actual king was on g1. Both methods
  placed about 80% of king probability on e1. More valid histories improved
  overall piece prediction without resolving this critical hidden event.
* **Misty Resolve game 101220103, Black, ply 24 (case 10).** Ordinary PG put
  97.6% of king probability on e2. Ancestor updates moved most mass back to e1
  and increased distinct placements from 10 to 32. The actual king was on g1,
  and neither collection contained a king there. Rejuvenation changed the
  earlier history but still did not cover the relevant possibility.
* **Misty Idle game 101220203, Black, ply 24 (case 15).** Hidden-square error
  improved from 0.4245 to 0.3985, while king-location error worsened from
  1.203 to 1.531. The candidate concentrated 70.7% of king mass on e1; the
  actual king was on g1. A global board prediction metric can improve while
  a tactically consequential hidden-piece estimate worsens.
* **Auxiliary game 101220003, White, ply 24 (case 2).** The candidate reduced
  the bias toward a black king on e8 (77.0% to 57.8%) but gave more mass to
  d7, e7 and c8. The true king was on g8. Overall hidden-square prediction
  worsened from 0.6241 to 0.6882 despite a better king-location Brier score.

These audits cannot distinguish an unsuitable uniform-move prior from incomplete
mixing on their own. They do demonstrate that legal, fully observation-compatible
histories need not be useful approximations to these opponents. Diversity alone
is not an adequate selection objective. Any successor should first revisit the
existing learned trajectory priors and their failed qualification evidence, then
isolate target-probability quality from sampler mixing on a registered small
exact case before proposing a fresh sequential-history evaluation. This study
does not authorize relaxing its failed gate or launching the current component
in strength games.

## Verification and provenance

Exact finite transition matrices preserved their targets to less than 7e-16 L1
error. The deliberately truncated suffix control violated stationarity by
0.04944, showing the test detects that important error. Eighty synthetic chess
outputs and all 8,950 selected development histories passed independent Python
replay checks, including both hypothetical private streams and full-path target
probability. One-operation scheduling matched uninterrupted outputs exactly.

Sixteen disjoint four-logical-CPU lanes ran under the parent compute lock; peak
worker RSS was below 40 MiB. No GPU was needed. The entire study took 41.2 seconds.
Supervisor 4004391 completed at 06:56:55 UTC and was verified absent before fetch.
The local artifact review checked 119 source/input pins, 260 sealed artifacts,
16 audit files, affinity assignments and summary arithmetic. The original design
and implementation retain their preregistered hashes.

Evidence:

- [Registered protocol](../benchmarks/plans/sketch5-particle-gibbs-2026-11-18-v1.json)
- [Complete review and case metrics](../results/sketch5-particle-gibbs-2026-11-18-v1/review.json)
- [Mechanics qualification](../results/sketch5-particle-gibbs-2026-11-18-v1/qualification.json)
- [Independent local artifact review](../results/local-particle-gibbs-review-2026-11-18-v1.json)
