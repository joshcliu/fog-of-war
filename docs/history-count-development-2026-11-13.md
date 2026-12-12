# Exact native history-likelihood counting

Status: complete. Acceleration gate passed; inference gate failed. No playing
integration, strength result or checkpoint change.
Protocol: `benchmarks/plans/sketch5-history-count-2026-11-13-v1.json`.
Output/job: `results/sketch5-history-count-2026-11-13-v1`.
Exact supervisor2950877 was verified absent at23:46:45UTC. Source is free.

The exact bridge implementation materialized every legal child, its FEN and
both players' observations to obtain one likelihood. On known own moves it also
expanded siblings that were immediately discarded. The new isolated native
function follows known actions directly and counts compatible hidden actions.
It still uses the frozen rules and the same denominator of all legal hidden
actions; repetition counts and terminal endpoints remain explicit.

`research/history_bridge_count.py` inherits the existing proposal, cache,
resampling and telescoping weight logic. Its flag defaults off. The native
library also retains the frozen expansion ABI. No production bot imports it.

The staged preflight covers native/referee rules, three-way scalar likelihood
agreement with the expanded native and independent Python versions, special
moves, terminal endpoints, synthetic repetition counts, default-off parity and
deadline resumption. Failure stops before the case batch.

The development batch uses all 120 previously consumed cases: 20 game families,
both sides, at plies16/32/48, with fresh seeds2111193001–2111193120. This is
engineering development, not unseen-position qualification. Thirty-two pinned
CPU workers compare direct/expanded counting at fixed24000work units and a
three-second clock; a uniform native control receives the same wall budget.
Each query uses64particles and50ms execution slices. Referee truth metrics are
computed only after actor outputs are sealed.

The acceleration gate requires exact fixed-work equivalence, median speedup at
least2× and six additional completed queries versus expanded counting. A
separate inference gate requires six additional completions versus uniform,
at least one48-ply completion, at least5%hidden-square Brier improvement and no
occupied/empty-square regression. Passing allows a fresh qualification protocol,
not playing integration. Failed runs and all cases remain in the evidence.

No GPU is useful for this bounded C++ counting experiment. The supervisor caps
aggregate memory at64GiB and runtime at one hour. No automated follow-up,
arena upload, default change or game batch is part of this protocol.

## Results and interpretation

All120cases completed without runtime, provenance or deadline failures. Median
fixed-work speedup was2.012× with identical sampled histories and weights.
The native/referee contracts covered251positions,7483children and7128recorded
own extensions. The scalar contracts checked407potentials against two other
implementations, plus both colors, live/terminal endpoints and resumption.

| Three-second arm | Complete | Exhausted | Still running | Hidden Brier | Complete at ply48 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Uniform native | 57 | 48 | 15 | .67938 | 0/40 |
| Expanded exact bridge | 18 | 3 | 99 | .77348 | 0/40 |
| Scalar exact bridge | 28 | 8 | 84 | .74110 | 0/40 |

All ten extra completions versus expanded counting were ply16queries; none
contained the exact true endpoint. On ply48queries, average reconstructed depth
was29.925uniform,12.45expanded and17scalar. Maximum scalar wall-mode slice was
87.76ms; maximum allowed was550ms. The study took174.8seconds including its
supervisor, with15.41GBpeak aggregate RSS and32CPUlanes, no GPU.

For `0qmw2ug6-black-ply32`, fixed24000work units produced exactly the same
14-ply partial reconstruction in3.921seconds expanded versus2.066seconds scalar.
Under3seconds the scalar reached17plies, versus12expanded. Uniform reached31
and exhausted. This is acceleration of the same inference path, not recovery
of the decisive capture sequence. More speed did not fix the available support.

The independent closed review passed174inputpins,600exports,9280pathrecords and
435971weightentries, including separate hidden-square error calculations and
gate arithmetic. See `results/local-history-count-review-2026-11-13-v2/review.json`.
The first reviewer failed on an absent normalized-weight field in an empty
generation; its source/failure are preserved. V2 handles zero survivors explicitly.
No actor, sampler, fitting or game run was repeated for that reporting repair.

The qualified technical component may replace expanded scoring in later
registered research studies. The inference method remains unqualified for a
playing checkpoint. Larger-scale history generation or a different proposal
must demonstrate late-game usefulness; separately, coherent private rollouts
still need a competent rollout policy and policy-specific continuation targets.
See the [actionable research addendum](cross-game-actionable-addendum-2026-11-13.md).
