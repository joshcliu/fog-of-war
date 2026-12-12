# RC12c overnight belief study

**Completed December 1.** All 32 safety and 2,048 normal-clock games finished with zero forfeits or worker errors. No challenger qualified for confirmation. Each cell below gives game points.

| Arm | vs v10 / 256 | vs v9 / 128 | vs v8 / 128 | Field / 512 |
|---|---:|---:|---:|---:|
| Stock RC12c | 138.5 | 78 | 95 | 311.5 |
| More diverse boards | 122.5 | 83.5 | 103.5 | 309.5 |
| Softer opponent model | 129 | 78.5 | 95.5 | 303 |
| Both changes | 139 | 78.5 | 95 | 312.5 |

Both changes together gained one point over the 512-game field. The seed-paired 95% interval for the field score difference was −5.1 to +5.3 percentage points. Against v10 the combined arm scored 81.5/128 as White and 57.5/128 as Black. Stock scored 71.5 and 67 respectively. A post hoc combination of the White treatment rows and Black control rows would score 148.5/256 against v10 (58.0%). Testing this color split would require fresh seeds. [Final decision and paired estimates](../../../results/arena-route/rc12c-overnight-belief-20261201-v1/decision.json)

The study measures whether the solver benefits when more plausible but less common positions make it into search. All four arms use the identical castling-fixed RC12c Linux release. They retain up to 256 carried roots and request 128 fresh weighted boards. When the belief has fewer than 128 boards, the whole belief fits in that request.

| Arm | Guaranteed heaviest fresh boards | Remaining weighted draws | Engine coefficients in opponent-move probabilities |
| --- | ---: | ---: | --- |
| stock | 96 | 32 | RC12c default |
| diverse | 32 | 96 | RC12c default |
| softer | 96 | 32 | Half the default coefficients |
| both | 32 | 96 | Half the default coefficients |

The softer setting reduces the penalty and rewards supplied by Stockfish when weighting a possible opponent move. The learned move table still contributes its original logits. Reducing the guaranteed set changes which boards get into search even with the same belief. In combination these interventions can also dilute informative boards, which makes the interaction worth testing.

The [protocol](protocol.json) registers 32 safety games followed by 2,048 normal-clock games. Each arm plays 256 against v10 and 128 each against v9 and v8. Seeds are shared between arms, with each bot playing each color. Each game archives the replay, private traces and launch settings. [The scoring code](score.py) estimates both main effects and their interaction and adjusts for three challenger comparisons when selecting an arm. A positive result qualifies at most one setting for fresh confirmation.

From this checkout, inspect the detached job with the existing authenticated socket.

```sh
python3 benchmarks/arena_route/tools/remote.py 'cat /mnt/md0/jcliu/fow-arena-route/runs/rc12c-overnight-belief-20261201-v1/progress.json'
```

The same directory contains `error.json` if the controller stopped for review, and `decision.json` when the field completes. The [dispatch receipt](../../../results/arena-route/rc12c-overnight-belief-20261201-v1/dispatch-receipt.json) records the process and immutable source hashes. Game duration in the preceding 800-game matched panel implies about 8.4 hours of normal games at 28 lanes. Startup, safety and lane availability add to that estimate.
