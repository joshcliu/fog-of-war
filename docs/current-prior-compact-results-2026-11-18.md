# Equivalent policy encoding is faster; modeled beliefs still miss admission

All 320 three-second Sketch5 chains and 16 independent replay/target audits completed.
The computational component qualified: unchanged model probabilities and fixed-work
sampler trajectories, with 1.566× / 1.608× median speedup for the two frozen models.
The inference-quality cohort failed its registered gates. No playing integration,
games, stronger-policy checkpoint or arena upload follows. Frozen v5 remains selected.

| Measurement | Uniform | Original model 1 | Compact model 1 | Original model 2 | Compact model 2 |
|---|---:|---:|---:|---:|---:|
| Completed sweeps | 887 | 352 | 558 | 359 | 560 |
| Mean distinct placements | 22.08333 | 8.75000 | 14.33333 | 8.25000 | 13.87500 |
| Hidden-square Brier | 0.28080 | 0.29015 | 0.28108 | 0.28098 | 0.26488 |
| Occupied-hidden-square Brier | 0.57342 | 0.54714 | 0.53482 | 0.53177 | 0.51385 |
| Empty-hidden-square Brier | 0.15155 | 0.17767 | 0.16911 | 0.17050 | 0.15530 |
| King-location Brier | 0.79772 | 0.79373 | 0.71732 | 0.77285 | 0.68456 |
| Actual-placement probability mass | 0.08008 | 0.09735 | 0.08037 | 0.10990 | 0.09406 |

The compact arms completed 58.5% / 56.0% more sweeps than their exact-target original
encoders. Their hidden-board error fell 3.12% / 5.73% relative to those originals.
Against uniform, compact model 1 was 0.10% worse and model 2 was 5.67% better. Both
improved occupied-square and king forecasts but worsened empty-square error:
11.58% for model 1 and 2.47% for model 2. Model1 also failed the immediate-risk
criterion. Both seeds were required; there is no selection of model 2 afterward.

The own-action risk audit has only one actual exposure among 230 legal moves
across seven White-to-act cases. All arms assigned that move positive risk.
Risk Brier was 0.0000603 uniform,0.0007086/0.0005000 old/compact model 1, and
0.0000283/0.0000071 old/compact model 2. This tiny positive count is a limitation,
not sufficient evidence of tactical safety. Black queries ended on White's turn.

## What changed in the implementation

`research/current_prior_compact.py` reconstructs the exact Current model inputs
without generating every historical legal menu or long-term-memory planes.
It still derives own castling rights and en passant from private observations
and recorded own actions. A 4096-entry sufficient-input cache shares identical
model evaluations across histories, with a second 4096-entry private-prefix
shortcut. History identities, repetitions and accumulated probabilities are
never merged. Extra bounded cache memory is part of the intervention; the two
neural checkpoints, target mixture, sampler and total clock remain unchanged.

The preflight compared 786 authentic/fixture prefixes and 64 fixed-work selected
trajectories, including castling, en passant, capture, hidden-input redaction,
capacity-one eviction and pause/resume. A transposition fixture proved two
distinct legal histories can reuse one policy evaluation without merging them.
All 711 histories completed by the original encoders in timed runs were exact
prefixes of their corresponding faster chains. All 2,716 timed selected histories
passed independent Python rules/private-view/target replay, including duplicates.

This demonstrates that the old encoder wasted useful compute and that the
optimization changes how far the sampler gets within its deadline. It does not
establish a calibrated learned opponent, convergence of short chains, or winning
play. More samples sometimes make a particular forecast worse.

## Concrete histories

* `t0ezkf2d`, Black, ply 48: White's actual king was hidden on g1. Model1's
  probability there rose 10.0% to 34.4%; model 2 rose 22.5% to 41.7%. Both approached
  uniform's 55.2%. Compact chains completed 8–9 sweeps versus 4–6 for originals.
  This supports a computational/mixing bottleneck in this case.
* `j0po58et`, Black, ply 48: the true king was also hidden on g1. Compact models
  doubled its mass from 6.25% / 8.33% to 12.5% / 16.7%, yet still placed most mass on
  f1. Uniform missed g1 entirely. The correct hypothesis can gain mass while the
  belief remains substantially wrong.
* `75kroaes`, White, ply 48: Black's king was hidden on g8. Compact model 1 increased
  its mass 42.9% to 57.3%, while compact model 2 decreased it 21.9% to 14.4% despite
  nearly doubling sweeps. Uniform assigned 9.0%. Overall hidden-board error also
  worsened in this case for both compact arms. Extra computation is not a
  monotonic per-position improvement.
* `rwfkmgjk`, Black, ply 48: compact model 2 discovered the true g1 king with 12.5%
  mass after the original missed it, but still favored c1. The previous cohort's
  different sampling seeds had assigned 81.3% to g1 with this same frozen model.
  That instability motivates checking mixing and initialization before treating
  a small conditional forecast as a model-quality verdict.

## Verification and limits

The local artifact review passed 206 pinned sources/inputs,677 sealed artifacts,
16 paired cases,16 disjoint CPU lanes and all summary arithmetic. Maximum chain
elapsed 3.009s, maximum indivisible operation 61.9ms, maximum worker RSS 450.8MiB.
The parent watchdog reports 147.3s. Supervisor 4111288 completed 07:32:43 UTC and was
verified absent at 07:33:11 UTC before fetch. Source/compute ownership is released.

These are the same consumed 16 ply 48 positions from 12 equally weighted families.
All began with an already valid archived reference. The other 24 of 40 late cases
remain excluded because no old reference existed. Model loading and constructing
those references were outside the three-second allowance. This is not a test of
zero-belief reconstruction, continuing across new observations, held-out strength,
or the deployed Misty search loop. The 1.6× result must not be described as a 1.6×
speedup of the submitted bot.

The useful component is retained; the failed quality cohort is closed without
rerolls or relaxed gates. The next design asks whether poor mode exploration
rather than just target quality explains the remaining history errors, before
any playing integration.

- [Registered protocol](../benchmarks/plans/sketch5-current-prior-compact-2026-11-18-v1.json)
- [Complete result and case metrics](../results/sketch5-current-prior-compact-2026-11-18-v1/review.json)
- [Fixed-work speed/parity](../results/sketch5-current-prior-compact-2026-11-18-v1/speed-review.json)
- [Local artifact review](../results/local-current-prior-compact-review-2026-11-18-v1.json)
