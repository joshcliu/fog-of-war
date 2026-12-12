# Combined correctness repair: first five pairs

This is a descriptive review of every outcome and both players in the first
five complete Linux screen pairs, seeds 2406101–2406105. It is not a selected
subset, a completed strength screen, or an independent terminal audit. All ten
closed records have successful executions and passing recorded game audits.
The candidate scored 7/10, with three losses and no draws. The remaining games
continue unchanged.

The [hashed telemetry review](../results/misty-combined-first-five-pairs-2026-11-05-v1/trace-review.json)
contains both sides' final twelve decisions, private observations, clocks,
retained-support counts, sampled risks and source-file hashes. This review reads
saved JSON only. It runs no engine, referee reconstruction or counterfactual
continuation. The registered independent terminal audit is still required.

## What the games show

Across 516 candidate decisions there were **zero emergencies or empty-belief
decisions**. The parent had five unfinished-empty emergencies among 518
decisions, all in candidate White 2406104. It recovered support before its final
move. Six of the seven candidate wins therefore occurred against a parent that
never used an emergency move. Different trajectories prevent attributing these
counts to a direct improvement in belief maintenance.

All three candidate losses ended with a searched move, a completed independent
king-risk scan, and completed material/catastrophe checks. Each chosen move had
minimum recorded king risk; none of the logged alternatives had zero risk.

| Game / candidate | Last decision | Retained support | Selected danger count | Own pieces before the move |
| --- | --- | --- | --- | --- |
| 2406101 White | ply 98, Kh4–h3 | 380; unfinished, previously truncated | 54/380 | King, three pawns |
| 2406101 Black | ply 101, Ka7–a6 | 262,144; unfinished, truncated | 165/1,000 sampled | King, one pawn |
| 2406105 Black | ply 115, Kg6–f5 | 4; complete, never truncated | 1/4 | King, rook, two pawns |

These are risk fractions under the retained/sample support, not calibrated
probabilities of the actual opponent's play. They do not prove the selected
move was optimal or that no alternative could save the actual game. They do
show that these endings are not explained by an empty belief or a skipped
last-turn guard.

## A four-board loss without support collapse

At ply 113 of 2406105 Black, the bot had one current board and chose Kh7–g6
with zero recorded immediate risk. After White's next move, Black had four
compatible current boards. The white rook could be on **d8, e5, d6 or d7**;
the other pieces were the same across all four saved roots. The current private
observation did not distinguish those rook locations. Enumeration was complete
and truncation had never occurred.

The chosen Kf5 was attacked in the e5-rook world. Other legal moves had their
own dangerous worlds; the recorded minimum was one of four for twelve actions.
This is an information problem that survives exact retained support, rather
than evidence that another recovery mechanism would repair this final turn.
Earlier choices, opponent likelihoods, and the value of gaining visibility
remain possible research questions. No alternative policy has been tested on
this case, and a successful hindsight escape would not establish stronger play.

## Representative win and remaining deadline limitation

In 2406102 Black, the candidate won in 47 plies with no emergencies on either
side. Its late sequence included Qd8–a5, Nb4xc2, Bf5xc2 and Qa5–c3. Both players
continued searching. By the candidate's last move it retained 29 boards with
complete, untruncated enumeration, while the parent retained 921 at its final
decision. This is a useful offensive win to preserve for later full replay
analysis; it is not proof that any single correction caused the attack.

The candidate had 130 decisions with an incomplete optional tactical check,
versus 93 for the parent. Median recorded decision times were 3.59s and 3.10s.
These are not forfeits or missing mandatory king scans. They describe different
positions under the same clock policy and cannot establish a direct runtime
regression. None of the three final losing decisions had such an incomplete
check. The prior failed timing and guard experiments remain negative evidence.

## Scope of the correction

Source inspection confirms that the combined arm preserves first-information-set
initialization, uses a fixed strategy profile within each full-width pass, sums
counterfactual contributions from all visited histories before clipping regrets,
and includes the acting player's private castling rights in information-set keys.
The existing native oracle checks these arithmetic properties; the frozen default
path is unchanged. The root Resolve-weight convention, last-iterate readout,
purification, search budgets, belief cap and guards are retained.

The combined arm is consequently a bundle of related correctness changes. Its
score cannot identify opponent reach weighting alone as the cause of any gain.
It also does not remove the existing approximations in root support, subgame
construction or leaf evaluation. Full completion, independent audit and fresh
five-opponent validation remain the next strength steps; no live candidate was
changed in response to this prefix.

## Additional complete pairs six and seven

The [next four closed records](../results/misty-combined-pairs-six-seven-2026-11-05-v1/review.json)
cover both colors and both players in seeds 2406106–2406107, without outcome
filtering. The candidate scored 3/4, bringing this descriptive prefix to 10/14.
It made 149 more decisions without an empty-belief or emergency decision; the
parent had three empty decisions. These remain partial strength results on
different trajectories, not a controlled belief-maintenance comparison.

The new loss, 2406106 Black, ended at ply 72. At its final decision the candidate
had 2,764 retained boards, complete enumeration of that retained set, and a
history of truncation. It used a searched move with all final guards completed.
Kh8 had the lowest recorded immediate king danger, 71/1,000 sampled boards;
there was no zero-risk alternative in the recorded scan. It used 1.37 seconds
of a 4.21-second allowance. This adds another loss that cannot be explained by
fallback use or a missed final king scan.

An earlier material sequence is more informative than that last king move. At
ply 25, the candidate retained and searched six boards. Across those roots the
hidden white bishop was on a2, b3 or d3, with two roots for each location; the
other variation was White's king/rook placement. The d3-bishop threat to Black's
e4 rook was therefore present in the searched support. Black chose h7–h6,
and its rook was captured on the next turn. Enumeration and both optional guards
were complete. The decision took 0.61 seconds of a 4.68-second allowance, with
7,833 tree nodes and an interrupted search. The trace does not identify the
precise stop reason, so this is not proof of a time-limit or capacity defect.

This is a useful future diagnostic position, but it does not by itself justify
a new material override. The six roots were already a truncated subset of all
compatible histories, their weights are not calibrated probabilities, and the
saved display values are not the resolving objective. The chosen h6 also had
the highest displayed mean value in that position. A counterfactual analysis
would need to examine the actual solver objective and continuations, with the
same private input and compute budget, before blaming either the evaluator or
policy extraction.

Later apparent queen and rook losses were exchanges: Re8xe1 captured a rook,
and Qc6xe4 captured the visible white queen before being recaptured. Counting
lost own pieces alone would misclassify them as unopposed hangs. All this
inspection uses saved JSON and private observations; it performs no new engine
or referee run, and the independent terminal audit remains outstanding.
