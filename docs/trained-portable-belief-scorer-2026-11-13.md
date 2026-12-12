# Portable inference with a fixed trained checkpoint

The lightweight NumPy budget scorer now has numerical qualification using
trained weights, in addition to its earlier untrained-weight qualification.
This is an execution check, not a new prediction or playing-strength result.
No model was added to the submission or connected to the bot.

The checkpoint was fixed before this test: the budget-only control with seed
2101131701 at epoch 8 from the completed spatial development study. That study
failed its model advancement gates; this numerical check does not reverse the
failure. No partial checkpoint from the active optimization study was used.

The earlier sixteen qualification perspectives include games assigned to both
fit and development by the newer grouped split. This check therefore used only
the eight perspectives from four games assigned to **fit**. No development,
validation or test examples were evaluated. These remain old, already-used
fixtures, not fresh generalization evidence.

| Check | Result |
| --- | --- |
| Incremental private observations | 998 |
| Actual decision scores | 499 |
| Maximum hidden-state difference | 0.000000417 |
| Maximum spatial-encoder difference | 0.000001431 |
| Maximum single-placement score difference | 0.000005722 |
| Maximum 256-placement score difference | 0.000006110 |
| Inventory masks | Exactly identical |
| Remaining-piece feature values | 3,932,160; exactly identical |
| Default-off / zero-projection controls | Eight each; exactly identical |
| Deadline interruptions | 72; no partial state commit |
| Local CPU 256-placement scoring p95 | 32.53 ms |
| Exported weights | 535,104 bytes |

Strict checkpoint loading verified the original attention-disabled model and
budget mode. The export explicitly omitted only its four unused attention
parameter tensors; the original Torch model and exported budget-only Torch
model produced exactly equal states and scores on all tested decisions. The
portable runtime loaded without importing Torch. Candidate permutations,
duplicates, malformed placements and mismatched history endpoints also passed.

All 106 input hashes matched before and after the one execution under the local
compute lock. It finished in 7.94 seconds with no failure. Existing runtime and
remote study source files were unchanged. Export SHA-256:
`0517a93b6362f4ebd5674446ff760d143fe8b8dba5dbbb58049750e58f249df1`.

The timing starts at an already encoded private endpoint. It excludes history
encoding and proposal generation and is not Linux/arena timing. The scorer
assigns likelihoods to supplied placements; it neither repairs missing worlds
nor certifies full-history reachability. New trained checkpoints and engine
integration still need their own qualification and predictive/playing tests.

Protocol: `benchmarks/plans/local-trained-budget-runtime-2026-11-13-v1.json`.
Runner: `benchmarks/belief_runtime/trained_budget_qualification.py`.
Result: `results/local-trained-budget-runtime-2026-11-13-v1/review.json`.
