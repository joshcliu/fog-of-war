# Private-history continuation pilot: completed and independently audited

V3 completed all 32 continuations from eight predeclared positions/four parent
pair families. The full study took 428.81s on 25 parallel Sketch5 lanes (50 physical
cores). Independent review passed 28 local source/input pins and 1,126 remote
source/payload/interpreter hashes, 96 startup records, all private RPC streams,
reconstructed rules/observations and clocks. Zero forfeits, censored outcomes,
source changes or protocol failures. No model was trained and no default changed.

Evidence: `results/continuation-value-review-2026-11-12-v3.json`,
`results/sketch5-continuation-value-2026-11-12-v3`, and
`results/continuation-value-development-dataset-2026-11-12-v3.json`.
The exporter extracts features only from the acting player's sealed private
messages; referee outcomes enter only the label/provenance fields. All branches,
seeds and both colors of a parent pair share one group. Four development groups
are insufficient for a training/validation claim.

## Outcomes, with important limits

Both sides use unchanged frozen v5 after a forced branch. This estimates outcomes
under that continuation policy from one actual hidden world, not the equilibrium
value of every world in the original belief. Initial history reconstruction is
cold and off-clock; the forced move costs zero and earns the normal 2s increment.
Thereafter normal inherited 180+2 clocks apply. These are not 32 strength games
between a candidate and incumbent, and the two-seed results are very noisy.

| Parent | Recorded move: points /2 | Alternative: points /2 |
| --- | --- | --- |
| pair01 White | `f1e1`: 1.5 | `f1d1`: 0.5 |
| pair01 Black | `d8d1`: 0.5 | `f6d5`: 0 |
| pair02 White | `d1e2`: 1 | `a2a4`: 1 |
| pair02 Black | `b4c3`: 2 | `a7a6`: 1.5 |
| pair03 White | `f1d3`: 0 | `d1e1`: 0.5 |
| pair03 Black | `a8d8`: 0.5 | `c6g2`: 0 |
| pair04 White | `d1f1`: 1.5 | `g1f1`: 1 |
| pair04 Black | `c8f5`: 1 | `e7f5`: 1 |

UCI actions and exact original values are authoritative in the JSON protocol.
No action was selected after seeing these outcomes. The alternative is the
highest-valued other legal action in the original sealed analysis.

Twelve of 16 parent-action branches produced different outcomes across their two
seeds. The recorded choice scored higher in five parents, the alternative in
one, and two tied. These counts do not establish a ranking with only four
independent families. They particularly caution against training on a single
counterfactual continuation as if it were an exact value.

There were 2,066 subsequent decisions: 2,054 normal search, four retained search
checkpoints, and eight emergencies with empty current belief. 492 decisions had an
incomplete timed guard. These are retained policy behaviors, not missing data.
Median charged turn time was 3.448s. Median rollout worker wall time was 226.67s,
maximum 396.13s; total overlapping worker wall time of 6,874.32s is not CPU time.

## Concrete paired comparison

After pair04 White's `g1f1`, the two continuations first diverged on Black's very
next decision. Both had 782 compatible worlds, sampled 32 roots, completed 192
iterations, and had complete guards. Their root sets had no overlap. One chose
`c8g4`, leading to White losing after four subsequent plies; the other chose `b6c7`,
and White eventually won. Thus a move that looked disastrous in one rollout
won in the other. Sampling/search variation is a plausible contributor; this
comparison does not isolate it from every timed-computation effect.

In pair04 Black's `c8f5` branch, the first White replies were `b2b3` versus `c1d2`. Both
had 708 worlds and 160 iterations, with one shared root out of 32. The eventual
outcomes again differed. Simply interpreting a replay's ending as proof that
the initial move was good or bad would discard this uncertainty.

## Preserved qualification failures

V1 failed all eight referee workers before constructing actors because the new
harness omitted the frozen package's chess dependency path. No games ran.
V2 repaired that path and passed 7/8 qualifications. The remaining case completed
16 search iterations, but its material guard consumed 4.801s and did not finish.
No rollouts ran under V2's stricter gate.

V3 used fresh seeds and a declared gate change: compare fixed-work raw policies,
values and roots deterministically, while recording the frozen timed guard's
normal interruption separately. All eight cases passed. 32 qualification actor
histories reconstructed with a 0.038s median and 3.069s maximum, no empty belief;
two of 16 qualification decisions had incomplete timed guards. None of the frozen
playing implementation was changed to make a case pass.

## Next architectural step

The pipeline is feasible, but this sample does not validate a neural value
replacement. Before fitting, inventory authentic historical private transcripts
by frozen policy, parent family, clock regime and eligibility for development;
exclude reserved confirmation/replication data and duplicate games. Register a
larger grouped collection with opponent-policy diversity and a fixed held-out
split. Compare calibrated existing search values and observation-only baselines
against a private-history/policy-conditioned predictor.

Root outcome prediction must be qualified separately from hypothetical frontier
counterfactual values. The latter additionally needs consistent joint histories
and opponent reach/continuation information. The
[literature note](continuation-value-literature-2026-11-12.md) explains this
distinction and the possible multi-policy critic direction. No automatic model
training, strength screen, arena upload or claim of top-five performance follows.
