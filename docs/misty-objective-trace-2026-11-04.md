# Resolving objective trace and conditional Maxmargin diagnostic

The read-only trace passed. The separate simplified Maxmargin switch passed its
mechanism checks but **failed its preregistered applicability gate**. It has not
been added to any playing candidate or checkpoint, and no strength games follow
this diagnostic.

## Why trace the objective

The [20-game repair postmortem](misty-seed-terminal-analysis-2026-11-04.md)
found a losing decision whose alternative had both a better displayed value and
lower estimated king risk. This alone does not establish a selection bug:
displayed values are unweighted historical visit averages, while the resolving
solver uses changing world weights. The original logs omit the full policy,
gadget weights and blueprint needed to reconstruct that timed decision.

The [registered observer](../benchmarks/plans/macos-misty-objective-trace-2026-11-04-v1.json)
recorded weights actually passed to the native solver, current child values,
gadget state and returned policy. Four known private development positions each
received an unobserved and observed 128-iteration solve. All four matched exactly
in move, policy, values, risks, roots, iterations, nodes, commits, snapshot and RNG
state. Readout took about 27–60 microseconds; all ordinary deadline and guard
checks passed. See the [gate](../results/macos-misty-objective-trace-2026-11-04-v1/gate.json).

These are frozen **Mac Idle Budget parent** solves with fresh controller
blueprints and recorded root subsets. They are neither the live Linux repaired
candidate nor faithful reconstructions of the original timed searches. No
referee truth entered decisions. The child values were observed before the last
weighted pass; a final expansion can follow, so they are not final action regrets.

| Development case | Final move | Best uniform current value | Best weighted current value | Last weight mass |
| --- | --- | --- | --- | --- |
| Six private worlds | g7c3 | g7c3 | g7c3 | 1.450 |
| Three private worlds | c3b2 | c6b4 | Undefined: all weights zero | 0 |
| 2404106 Black, ply 97 subset | a5b5 | a5b5 | a5b5 | 5.669 |
| 2404108 Black, ply 55 subset | c8c7 | b6a5 | c8c7 | 2.264 |

Weight mass above one is allowed by the upstream severity boost; these weights
are not normalized posterior probabilities. In the three-world case, a later
material guard changes the extracted policy action to c3b2. The fresh solve of
2404106 does not reproduce the original losing f5e6 choice. Neither observation
supports overriding the original policy using its displayed averages.

## Paper comparison and bounded switch test

Obscuro uses Maxmargin when its Resolve opponent chooses to exit everywhere,
and Resolve otherwise; its two root gadgets share the underlying search tree.
The paper also describes a smooth transition in its pseudocode. See
[Appendix C.1 and the algorithm](https://arxiv.org/html/2506.01242v2#A3.SS1).

The frozen upstream implementation has a disabled `FOW_GADGET_MM_SWITCH` option.
When Resolve is safe, that option substitutes a one-hot weight on the worst
current margin. This is a simplified best response, **not** a faithful
implementation of both learned root gadgets in the paper. The missing transition
is a research hypothesis, distinct from the confirmed regret-reset correctness
bug already being tested on Sketch5.

The [development protocol](../benchmarks/plans/macos-misty-margin-switch-development-2026-11-04-v1.json)
changed only this environment option in the same four fixed-work cases.
It checked that each switch occurs only when safe, picks the declared worst
margin, leaves gadget state unchanged, and retains exact default-off parity.
Only the three-world case activated: 122 of 128 passes received nonzero switched
weights. Its internal policy changed, but the material guard retained the same
final c3b2 move. The other three cases were unchanged. The
[mechanism gate passed](../results/macos-misty-margin-switch-development-2026-11-04-v1/gate.json);
this is not evidence of better choices.

## Applicability result and stopping decision

The [next protocol](../benchmarks/plans/macos-misty-margin-switch-applicability-2026-11-04-v1.json)
fixed twelve Black private streams: the fifth and sixth balanced timing pairs
from each of the three completed timing arms, both candidate colors. It selected
the first searched decision at or after ply 20 with 2–32 logged roots and no
error, without outcome, threat, value or activation filtering. One stream had no
eligible position and was skipped without replacement.

All 33 processes covering the remaining eleven positions passed private legality,
fixed-work, elapsed, completed-guard and fingerprint checks. The switch activated
in two positions (37 and 126 passes), changing the returned internal policy in
one. **No final move changed.** The rule required at least eight eligible cases,
two activations and one changed final move, so applicability failed. The
[complete gate](../results/macos-misty-margin-switch-applicability-2026-11-04-v1/gate.json)
preserves every case, including the negative results.

No added cases, rerolls, whole-turn safety games or strength games are admitted
for this switch by that protocol. This bounded result does not prove Maxmargin
is useless; it shows that this simplified switch did not affect final decisions
in the declared sample. The Black-only, fixed-subset, fresh-blueprint diagnostic
cannot establish whole-game behavior or playing strength.
