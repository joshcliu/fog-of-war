# Native counterfactual correction: local evidence

The isolated [correction protocol](../benchmarks/plans/macos-misty-counterfactual-repair-2026-11-04-v1.json)
completed 24 locked sequential processes and passed all gates. The frozen native
module and defaults remain unchanged. The new module's SHA-256 is
`31874ef7c857352298e2f9ba72ee3ed71bfe6064b7689feaec0ee4980cac65c8`.

The independent terminal-history oracle agreed with all 216 native passes
across 36 scenarios. Six malformed-input cases rejected the update without
changing existing statistics. Six old-method native comparisons and two
full-controller fixed-work comparisons were exactly equal with the flag off.
Four 20,000-iteration Kuhn runs covered both colors and root orders. Each
returned policy had NashConv about 9.7e-17 and the correct value (magnitude
1/18); diagnostic average-policy NashConv was about 9.4e-5. The candidate still
returns its last policy; averaging was not added.

Four existing private development contexts passed whole-turn checks. Three
selected the same move as the parent; one changed from f6d5 to e5e4. Those
choices were not followed by simulated continuations, so they do not establish
improvement. Maximum measured corrected native-call duration was 0.20 ms;
whole-turn budgets, roots and tree caps were unchanged. The contexts were
re-rooted from recorded private retained worlds, not full historical reproductions.

## First wire attempt: stress-clock failure preserved

The [V1 wire protocol](../benchmarks/plans/macos-misty-counterfactual-wire-2026-11-04-v1.json)
stopped after its first game, seed 2252101 with candidate White. The game reached
the 32-ply cap and drew, without a forfeit, UCI restart or solver error. All
16 decisions on each side lacked a completed mandatory independent king-risk
scan, so the audit correctly failed. No further V1 games ran.

This protocol mistakenly copied the 15+0.1 stress clock from the separate
early-guard study. It is not the 30+1 short clock used to validate frozen Idle
Budget and the current timing cohort. At 15 seconds, the unchanged formula
allocates 0.18 seconds. Search reserves 10% (18 ms), while the final publication
deadline is 10 ms earlier than the budget. At an exhausted search deadline that
leaves 8 ms, below `prepare_king_guard`'s 12 ms minimum. Both arms reproduced
this limitation. Candidate native calls remained below 0.16 ms, parent calls
below 0.07 ms. This does not certify either bot safe at such a small allowance.

## Separate standard-clock safety study

V2 uses fresh seeds 2262101–2262102 (30+1) and 2262201–2262202 (180+2), both
colors, with an 80-ply cap. It retains the same candidate binary, flags, source,
strict completed-guard audit, 100 ms residual limits and resource controls.
The V1 failure is not rerun, overwritten or counted toward the new study.
This changes the test clock to the established controller envelope; it does
not fix or waive the very-short-clock failure. All eight games must pass before
any separately registered strength screen. Mac evidence cannot meet the Linux
goal, and the remote timing cohort continues unchanged.
