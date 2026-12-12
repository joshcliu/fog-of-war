# Public-prior exploration qualification results

V2 completed on Sketch5 in 143.78 seconds. All 39 executions and the independent
fetched audit passed: 37 source/input pins and 1,138 total runtime/input pins
were unchanged. The exact frozen binary, rebuilt parent and patched default-off
binary matched. Native sampling, malformed-input rejection, RNG parity,
zero-regret action support and KLUSS-scope restoration passed.

Both frozen Current models converted to NumPy with maximum probability errors
1.94e-7 / 4.17e-7. One-thread p95 inference was 1.07 / 0.84 ms. Only the first
preselected seed is the candidate; there was no refit or test-based selection.
All eight fresh private histories reconstructed and completed the full 64-iteration
comparison without evaluator restart, deadline interruption or illegal move.
Parent and patched-Off matched exactly in all eight cases.

Learned proposals activated in all eight cases and changed policy/value/tree
results versus uniform proposals. **The final selected move was identical in
all eight Learned-versus-Uniform comparisons.** Both proposal arms changed one
move relative to Parent. This qualifies the mechanism and its cost, not playing
strength or superiority of learned guidance. No game score exists for this bot.

V1 remains a compilation failure (missing final Rust delimiter); no diagnostic
case ran in V1. Its original 34 inputs are preserved in registered-sources.zip.
V2 used fresh groups/seeds and changed only the delimiter, with unchanged gates.

Evidence: results/public-prior-foundation-review-2026-11-12-v2.json and
results/sketch5-public-prior-foundation-2026-11-12-v2. The next bounded test is
on-policy safety followed by fresh 24-game comparisons against the matched
uniform exploration arm and frozen v5. Inference must be charged to each turn.
No default change, confirmation or arena upload follows this qualification.
