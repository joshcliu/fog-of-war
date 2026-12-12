# Completed-pass preservation qualification

The Linux qualification passed all 40 diagnostic decisions and both standalone
package launch checks. An independent read-only review verified the artifacts,
source/package hashes, private inputs, clocks and required king checks.

For both Growth and Native Policy, all four original-versus-disabled comparisons
matched. Enabling the repair retained the fixed-work move, root boards, tree
size, solver iteration count and action values on all four histories. All eight
short-clock decisions returned a checked search move within their allowance.
These are regression and mechanism results, not playing-strength evidence.

The four paired fault tests reproduced the specific ordering defect: each
original completed one native equilibrium pass, then lost that result when
the next expansion was interrupted. Each repaired version returned a legal,
king-checked first-pass decision for the same private endpoint. Neither native
solver bytes nor Stockfish bytes changed. The source feature defaults off.

The original eight safety games remain failed as a cohort because one comparison
bot had a natural evaluator deadline before saving a policy. There were no
forfeits. No normal games ran and none of those safety games was replayed. The
forced-interruption tests establish the code defect and its repair; they do not
prove which exact Stockfish call caused that original natural interruption.

Frozen research packages:

- Growth 128 RC3: `results/sketch5-pre-expansion-qualify-2026-11-17-v1/growth/fogitos-anytime-growth-128-rc3.zip`
  SHA-256 `a4706984c6e01640f7259993938c722d05c5d3e980885a5e1cc36d488620522f`.
- Native Policy 128 RC2: `results/sketch5-pre-expansion-qualify-2026-11-17-v1/native/fogitos-anytime-native-policy-128-rc2.zip`
  SHA-256 `d4fe71c4c5be08fb71c4c0e49ef3291899b6a14a734d736ef4fc3242e5df1df1`.

Supervisor 635431 completed at 20:33:26 UTC and was verified absent. No source
lock remains. The next authorized step is a separately preregistered fresh
eight-game safety check and two 24-game normal-clock comparisons: repaired Native
Policy versus repaired Growth and frozen v5. Both research opponents must share
this publication repair, with unchanged clocks and 128 roots. Use fresh seeds,
preserve all old failures, and require both complete cells to reach 15 points
with zero forfeits and clean audits. No successor job or seeds are registered
yet. Frozen v5 remains the selected release; no upload or promotion occurred.

The repair only moves existing first/every-32-pass checkpoints. It does not
preserve every intervening pass, an incomplete evaluator batch, or the search
tree across moves. Root initialization can still expire before any complete
solver pass. Those are separate remaining architecture questions.

Evidence: `results/local-pre-expansion-qualification-review-2026-11-17-v1.json`
and `results/sketch5-pre-expansion-qualify-2026-11-17-v1/review.json`.
