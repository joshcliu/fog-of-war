# Inventory-conditioned learning: completed, prediction gate failed

The four-model study completed cleanly on Sketch5 in 3,450.5 seconds. Both
inventory-trained seeds failed the preregistered prediction gate. They improve
on imposing inventory constraints after training, but still produce worse
piece-location probabilities than the raw-decoder controls. No model enters
the playing bot, and no games or submission change follow this result.

| Seed | Relative post-opening NLL improvement over matched constrained control | Absolute NLL gain, paired 95% interval | Gate |
| --- | ---: | --- | --- |
| 101170001 | 4.28% | .02022 [.01866, .02185] | Failed |
| 101170002 | 3.94% | .01852 [.01699, .02011] | Failed |

Both gains have positive intervals but fall below the fixed 5% minimum. Each
comparison uses 689 eligible test games from 318 families, with 10,000 family
bootstrap resamples. The full test split has 696 games; games without the
specified post-opening hidden-information context do not enter that metric.

## Sample quality

Lower Brier is better. These are game-averaged sample metrics, not game scores.
Each configuration generated 351,232 placements across 5,488 private contexts.

| Seed | Training / decoder | Hidden-square Brier | Occupied-hidden-square Brier | Invalid inventories | CPU p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| 101170001 | Raw / raw | .28555 | .84045 | 270,177 | .157s |
| 101170001 | Raw / inventory | .31490 | .90849 | 0 | .199s |
| 101170001 | Inventory / inventory | .29646 | .86792 | 0 | .201s |
| 101170002 | Raw / raw | .28273 | .82556 | 268,064 | .153s |
| 101170002 | Raw / inventory | .31752 | .89797 | 0 | .202s |
| 101170002 | Inventory / inventory | .30073 | .86146 | 0 | .199s |

Training with the constraints improves both Brier metrics relative to applying
those constraints only at inference. However, both metrics remain worse than
the raw decoder for both seeds; their paired gain intervals versus that control
are strictly negative. Thus the failure is not merely missing an arbitrary NLL
cutoff. The models satisfy the inventory rules but are still less accurate about
where pieces are. The raw control's impossible samples are not a deployable
alternative or evidence that historical constraints should be discarded.

All candidates passed the 0.25 second CPU latency limit. Timing includes the full
private prefix, constraint construction, 64 draws, official observation checks
and two inventory checks. These are pinned Linux prediction measurements, not
arena-equivalence or chess-strength evidence. No GPUs were available; four
matched CPU fits completed all 8 epochs and all four validation selections were
sealed before the six test evaluations.

## Integrity and closure

Exact supervisor 1752523 was verified absent at 13:05:56 UTC. The terminal reports
no execution failure, unchanged provenance and a failed scientific gate.
The independent remote reviewer reconstructed selected validation/test
likelihoods and every saved sample, including inventory and official-view
checks. All 76 worker executions succeeded. Peak aggregate RSS was 30,125,150,208 bytes.

The closed study was then fetched once. The independent local review checked
all 8,104 artifacts, 4,609 local source/data pins and the remote Python pin. It
verified all exported data, complete epochs, validation-only selection, six
evaluations and CPU-worker records, then reproduced the family bootstrap using
a separate count-based calculation. It agreed with both failed gates. No
threshold, checkpoint, epoch or seed was changed after evaluation.

Records:

- Study: `benchmarks/plans/sketch5-inventory-learning-2026-11-13-v1.json`.
- Closed status: `results/inventory-learning-final-status-20261113-v1.json`.
- Remote result: `results/sketch5-inventory-learning-2026-11-13-v1/review/result.json`.
- Local independent review: `results/local-inventory-learning-review-2026-11-13-v1/review.json`.

## What changes next

The simple training/inference-mask mismatch explains part, but not all, of the
sample-quality deficit. Preserve these models as failed research checkpoints.
Do not repeat fits or reuse their test families to certify another candidate.

The next development question is whether sequential square decoding is forcing
inventory corrections into late placements after earlier sampled choices have
already consumed the available piece counts. Instrumentation can measure this
on training families using frozen weights and unchanged random draws. Position
in the decoder is confounded with board geometry, so late errors alone would
not prove causation. Any new representation or training objective must follow
that diagnosis with its own qualification and fresh held-out evaluation.

The portable scorer and Resolve-prior compiler remain engineering-qualified
components only. Neither is a reason to bypass this failed prediction gate.
