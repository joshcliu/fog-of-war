# What the first ten repair pairs show

This descriptive postmortem covers both players in the first ten complete
balanced pairs of the seed-only repair screen: 20 games, 12.5 candidate points
(10 wins, five draws, five losses). The prefix was fixed by seed order, with
no result filtering. It does not select a candidate or replace the full cohort.
The bounded local audit reconstructed every replay under the official referee,
checked the last private observations and recorded moves, and labeled all legal
one-ply alternatives to both players' final decisions. No controller ran and
no policy received referee truth.

## The five losses have different causes

| Candidate game | Final action | Decision source | Belief at decision | Immediate alternatives in postgame truth |
| --- | --- | --- | --- | --- |
| 2404101 Black | e3-e2 | Emergency | Empty, unfinished, truncated | Kg8-h8 only |
| 2404105 Black | Ka4-a3 | Emergency | Empty, unfinished, truncated | Ka4-a5, Ka4-b3, Ka4-b4 |
| 2404106 White | Rc5-e5 | Search | 1,502 boards, finished, never truncated | Ke4-d3, Ke4-f3 |
| 2404106 Black | Kf5-e6 | Search | 1,788 boards, unfinished, truncated | Ra5xb5, Kf5-f4, Kf5-f6, Kf5-g6 |
| 2404108 Black | Bb6-d8 | Search | 4,668 boards, finished, previously truncated | Kc8-b8, Kc8-c7, Kc8-d8 |

All five had an actual immediate escape. That is a referee-only retrospective
fact, not proof that the escape was identifiable from private information,
that a policy would choose it, or that any continuation wins. The final input
clocks were approximately 127, 131, 175, 135 and 141 seconds respectively;
none was a timeout or clock-starved technical failure.

The three searched losses all completed the independent 1,000-world king-risk
scan. None had an action with zero estimated danger. In two, the chosen move
already had minimum estimated danger:

- White 2404106: Rc5-e5 had 48/1,000 danger. The actual surviving king moves
  had 202/1,000 and 250/1,000. Telemetry reports finished enumeration with no
  truncation, but the sampled fraction is a uniform retained-world statistic, not a calibrated
  opponent posterior. A hidden attacker can occupy a low-frequency world.
- Black 2404108: Bb6-d8 had 35/1,000 danger. The actual surviving king moves
  had 56/1,000, 57/1,000 and 190/1,000. More aggressive minimum-risk selection
  would retain the losing move here too.

Black 2404106 is different: Kf5-e6 had 181/1,000 sampled danger and displayed
value -0.903; Ra5xb5 had 51/1,000 and -0.587. The ordinary material and
catastrophe checks expired, retaining the extracted move. The completed final
king guard requires a zero-risk alternative and therefore did not redirect.

This is not sufficient evidence of a solver selection defect. The
[earlier source review](capacity-early-safety-2026-11-04.md)
established that the displayed action values are unweighted visit averages,
while the resolving strategy learns under gadget world weights. The chosen
action comes from the purified root strategy, not an argmax of those displayed
values. The current log lacks its exact policy probabilities, gadget weights
and prior blueprint. A faithful explanation would need a read-only diagnostic
of those quantities with parity, rather than calling one move dominated using
incomparable objectives. No value-based guard was implemented from this case.

## Coverage and draws

Across these 20 games, the candidate made 1,163 decisions including 15
emergencies; the parent made 1,168 including five emergencies. Every empty
decision on both sides had unfinished enumeration. There were no
finished-empty decisions. Optional guards were incomplete on 155 candidate
and 167 parent decisions. These are descriptive trajectory-dependent counts,
not causal effects of the solver initialization repair.

All five draws were threefold repetition. Four occurred while the candidate's
displayed final value was negative (approximately -0.64 to -0.96), and the
fifth was approximately +0.03. The opponent's corresponding values were
positive. Neither player's last position had an immediate winning action in
the one-ply referee audit. Private observations repeated, but equality of
private observations alone does not certify a repeated full position or prove
that avoiding repetition improves the result. A blanket repetition penalty
could turn useful defensive draws into losses.

## Consequence

Finish both registered repair screens unchanged. The negative exposure-guard
diagnostic and previous risk-only review do not justify more end-of-turn
overrides. The evidence separates three questions: retaining usable beliefs,
how compatible worlds are weighted, and what objective the solving strategy
actually optimizes. It supports investigating policy/weight traces before
another value-based intervention. No new strength result, threshold change,
candidate selection, upload or default promotion follows from this postmortem.

Evidence: [protocol](../benchmarks/plans/macos-misty-seed-terminal-analysis-2026-11-04-v1.json),
[complete postmortem](../results/macos-misty-seed-terminal-analysis-2026-11-04-v1/audit.json),
[bounded execution](../results/macos-misty-seed-terminal-analysis-2026-11-04-v1/progress.json),
[earlier risk calibration](misty-risk-calibration-2026-11-04.md).
