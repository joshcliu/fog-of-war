# Where the first lasting piece losses occur

In 768 full-clock games against frozen v10, stock RC12c suffered a first lasting nonpawn loss in 185 games and earned 47.5 points in those games. In 62 games the piece had just moved to an empty square and the capturer was hidden from Fogitos before the move. Forty-four of those 62 began within two points of material equality. RC12c earned 13.5 points across the 62 games. These figures identify decisions to investigate. They include sound sacrifices, already losing positions, and later errors by either side.

## Historical matched comparison

Stock and RC16 each played 768 games on the same 384 seeds in both colors, scoring 404.5 and 403.5 points respectively. Columns headed “close” count games with a starting material margin between −2 and +2 before the first loss. The incidence difference is RC16 minus stock, as a percentage of **all** 768 games per arm. Intervals come from 5,000 bootstrap resamples of matched two-color seed blocks. The JSON also reports per-color counts, paired intervals for the change in close-position incidence, and changes in the unconditional point contribution of each category. [Complete counts and estimates](../../../results/arena-route/rc18-quiet-frontier-20261202-v1/historical-material.json)

| First qualifying event | RC12c games | RC12c points | RC12c close | RC16 games | RC16 points | RC16 close | Difference in incidence, pp (95% interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Quiet landing, hidden capturer | 62 | 13.5 | 44 | 46 | 11 | 33 | −2.08 (−4.82, +0.52) |
| Capture landing, hidden capturer | 60 | 15 | 31 | 68 | 15.5 | 40 | +1.04 (−1.69, +3.78) |
| Other piece or newly promoted piece, hidden capturer | 46 | 13.5 | 32 | 47 | 12.5 | 31 | +0.13 (−2.21, +2.47) |
| Capturer already visible | 17 | 5.5 | 10 | 18 | 5.5 | 13 | +0.13 (−1.17, +1.56) |
| No qualifying event | 583 | 357 | — | 589 | 359 | — | +0.78 (−3.13, +4.82) |
| **Any qualifying event** | **185** | **47.5** | **117** | **179** | **44.5** | **117** | **−0.78 (−4.82, +3.13)** |

The 16-game drop in hidden quiet losses came with eight more hidden losses after captures. Both builds had exactly 117 first losses of any kind from close material. The matched data allow a meaningful change in either direction for overall incidence. Because the two arms reach different positions, the table cannot establish whether switching a particular move saves a game.

## Replay definition

Using piece values 1/3/3/5/9, find the earliest own move followed by an enemy capture of an own knight, bishop, rook, or queen for which the initial material margin has fallen at least three points after the next own move. This window gives immediate recaptures credit and includes the value of a capture on the initial move. A terminal sequence that ends before the next own move does not qualify. The label concerns material still missing one reply later. Subsequent recovery remains possible.

Visibility is taken from Fogitos’s private observation *before* its initial choice. If the enemy capturer was visible then, count the game in the visible category. Otherwise classify by whether the captured piece was the one Fogitos had just moved to an empty or occupied destination. All other hidden captures form the third category, including a newly promoted pawn that was immediately taken. Each game contributes to exactly one row. The independent quiet-only opportunity count in this directory can also count a quiet loss after the game has already suffered a different first loss.

The analyzer requires a completed stage, verifies each compressed replay against its ledger SHA-256, checks both package and seed receipts, outcome and clock, frame sequence and lengths, and checks for duplicate slots or failures. It also verifies that the categories reproduce both the official total games and the exact point totals. The fetched historical ledger's SHA-256 was checked against the local copy. [Read-only analyzer](material_outcomes.py)

## When stock loses a quiet move to a hidden capture

In the separate quiet-only census, 39 of the 43 nonwins from close material had their first qualifying quiet loss after own move 30. The median was own move 54. Among the 43, 23 were White and 20 Black. Twelve lost a rook, twelve a queen, ten a bishop and nine a knight.

Long games allow more opportunities. Each stock game contributes eligible turns through its first qualifying quiet loss, or its last own turn followed by both an opponent reply and another own move. The rate includes all eventual outcomes and material balances. The last column counts games within two material points before the event that subsequently drew or lost. [Quiet-only event rows](../../../results/arena-route/rc18-quiet-frontier-20261202-v1/prior-stock-opportunities.json) · [Verified full-clock ledger](../../../results/arena-route/rc12c-white-belief-confirmation-20261201-v1/field/verified.jsonl.gz)

| Own moves | Eligible turns | First quiet losses | Per 1,000 eligible turns | Close nonwins |
|---|---:|---:|---:|---:|
| 1–10 | 7,626 | 1 | 0.13 | 0 |
| 11–20 | 7,604 | 2 | 0.26 | 1 |
| 21–30 | 7,502 | 5 | 0.67 | 3 |
| 31–50 | 12,436 | 25 | 2.01 | 13 |
| 51 onward | 8,485 | 38 | 4.48 | 26 |

All 43 original decision traces reported search, with 57.47–108.52 seconds on the clock. Two used the king-safety override. None reported a belief repair or stopped search. In two cases the search covered every compatible board and the belief had never been compressed. White moved its rook from d7 to d8, where a rook on c8 could take it, with all 14 boards covered. Black moved its queen from b8 to e5, where a queen on b5 could take it, with all 27 boards covered. Both selected their move with probability one. Original telemetry does not show the depth reached on those specific replies. [Original decisions, clocks and input hashes](../../../results/arena-route/rc18-quiet-frontier-20261202-v1/original-quiet-decision-metrics.json)

In fresh fixed-work reconstructions of those two private histories, the damaging capture was legal in 2/14 and 2/27 boards, respectively. In the rook position neither stock nor RC18 expanded the recorded capture. In the queen position stock expanded it on one of its two eligible roots and RC18 on neither. Both builds chose a different move from the original game in both positions. This rules out missing every threat board as the explanation in these two reconstructions. It also shows why a raw count of extra expansions cannot establish a saved game. [Paired private replays and per-root weights](../../../results/arena-route/rc18-quiet-frontier-20261202-v1/private-two-case-audit-v2/final.json)

The second replay allowed 5,200 target expansion attempts and matched the original 145 and 399 solver updates. RC18 now reproduced both original commitments. Before playing Rd8 it had expanded the capture and all legal responses on both dangerous boards. The opponent policy chose the capture with probability one on both, and no immediate recapture was legal. Before playing Qe5, it expanded the capture on one compatible board but missed it on the actual piece placement. Stock chose other moves in both replays. Differences in carried trees and weights limit attribution to a single cause. These histories illustrate separate questions: which replies receive search, and how the solver values the resulting position across the whole belief. [Per-case comparison against original logs](../../../results/arena-route/rc18-quiet-frontier-20261202-v1/private-two-case-highwork-v1/comparison.json)

## Applying the comparison to RC18

The same analyzer accepts the completed RC18 screen or confirmation directory. Compare quiet-loss incidence, total first-loss incidence, and overall match points on the same seed blocks. A drop in quiet-loss incidence accompanied by comparable increases in other losses or a worse overall score would argue against the proposed mechanism. The comparison is descriptive and does not alter the registered strength gates. [RC18 protocol](protocol.json)
