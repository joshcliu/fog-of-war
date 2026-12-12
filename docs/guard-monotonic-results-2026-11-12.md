# Monotonic king-risk guard diagnostic

The frozen v5 material-prune correction passed all 223 saved private contexts,
446 singleton/mixed comparisons and 1,028 synthetic comparisons on Sketch5.
Independent passive review rechecked legal actions, private observations,
source hashes and same-sample king risk. The old guard increased risk in 36
component comparisons; the corrected guard fixed all 36 and changed 50 moves.
Default-off action, RNG and samples matched. Cancellation retained the input
and restored RNG at both forced interruption locations. All 57 source pins and
1,155 runtime/input pins were unchanged. The job finished in 9.63 seconds using
24 disjoint four-logical-CPU lanes, without engines, models or games.

These are development component comparisons using the saved 32 search roots,
not exact reproduction of the unavailable live 1,000-world prune sample. The
correction only prevents material replacement from increasing the king-risk
fraction on its own evaluated worlds. It does not make that fraction calibrated,
repair every guard or establish a playing-strength gain.

The passive reviewer initially compared ordered root lists, but the sampler
returns a permutation. The corrected audit checks multisets and exact parent/off
sample-order parity; no candidate, input, run or gate changed or reran.

Evidence: results/guard-monotonic-review-2026-11-12-v1.json and
results/sketch5-guard-monotonic-2026-11-12-v1. The next separately registered
step is full-turn/default-off qualification, edge contracts and fresh safety
and strength games against frozen v5. No default promotion or arena upload.
