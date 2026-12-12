# v12-rc9 against submitted v11: 400 games (confirmation, 2026-12-06)

Plan `plan.json` (id arena-route-v12-rc9-confirm-v11-2026-12-06-v1, written before the first game, sha256
e74cf6f3...), run `runs/v12rc9-confirm-v11` on Sketch5, 13:33 to 14:09 UTC, 64 lanes, 180+2, seeds 2870000001+
(used in no earlier study). Candidate `release/v12-rc9` (zip sha256 9dc2aa72...) against packaged v11 (rc12c);
200 colour-balanced pairs, all 400 games played, no forfeit, no worker failure. `score.txt` has the scorer's
output, both sides' statistics, the tables by colour and line, the veto, queen and defence reports and the
sha256 of the rows (aba517b2...), the plan and the packages; `games.txt` lists every game with its first moves.

`v12-rc9` is `v12-rc8` (worker fast69 with the opening defence and the line veto, v11's engine and model) with
another wrapper `player.py` and `FOW_LINE_GUARD=1`: White plays line qh (2.Qd3 3.Bd2 4.c4 5.Qe3 6.cxd5), Black
plays line eb.

| | Games | W-D-L | Score | 95% interval |
| --- | --- | --- | --- | --- |
| **v12-rc9** | 400 | 281-47-72 | **76.1%** | 72.2 to 80.2 |
| as White (qh) | 200 | | 70.8% | |
| as Black (eb) | 200 | | 81.5% | |
| v12-rc8 (earlier run, other seeds; not robust) | 400 | 285-41-74 | 76.4% | 72.1 to 80.5 |
| v12-rc6 (earlier run, other seeds) | 400 | 243-67-90 | 69.1% | 64.9 to 73.2 |
| v12-rc3 (earlier run, other seeds; faulty) | 400 | 250-65-85 | 70.6% | 66.6 to 74.8 |

**By the registered bar (70% or more of the points, no failure of the candidate) the candidate passes: 304.5
points of 400, where 280 were needed.** The interval starts at 72.2.

## Where the points come from

"Won at once" is a candidate win by king capture within 16 plies. No game was lost that way.

| Colour | Branch | Games | Score | Won at once |
| --- | --- | --- | --- | --- |
| White | all (line qh) | 200 | 70.8% | 98 |
| | 6.cxd5 exd5 | 106 | 95.3% | 96 |
| | 6.cxd5 Nxd5, then 7.Qd3 (new) | 26 | 34.6% | 0 |
| | 6.cxd5 cxd5 | 6 | 8.3% | 0 |
| | 4...dxc4, line ends, the search retakes (new) | 31 | 51.6% | 0 |
| | 5...dxc4 6.d5 exd5 | 2 | 100% | 2 |
| | 2...c5 3.dxc5 4.Bd2 (new) | 16 | 53.1% | 0 |
| | line ended before 4.c4 | 11 | 31.8% | 0 |
| | v11 did not play 1...d5 | 2 | 50.0% | 0 |
| Black | all (line eb) | 200 | 81.5% | 113 |
| | 1.d4, 2.d5, 3.e4 exd5 4.exd5 Qa5 | 113 | 100% | 113 |
| | 1.d4, 2.d5, 3.c4 exd5 4.cxd5 Qa5 | 15 | 53.3% | 0 |
| | 3.Nc3 exd5 4.Nxd5, no scripted ...Qa5 | 10 | 25.0% | 0 |
| | 1.d4, 2.dxc5 | 6 | 41.7% | 0 |
| | 1.c4 (no line to play) | 50 | 65.0% | 0 |
| | other first moves | 6 | 75.0% | 0 |

- **The White side is where the screen and the changes put it.** qg scored 63.5% of 100 White games in the
  screen; qh 70.8% of 200 here. The three changed branches, against the same branches of qg: 4...dxc4 51.6% of
  31 (qg 16.7% of 12), 2...c5 53.1% of 16 (qg 37.5% of 8), the knight's retake 34.6% of 26 (qg 17.9% of 14).
  Each is in the direction expected; none is large enough alone to be proven by these counts.
- After 5.Qe3 v11's free move was ...Bd6 61 times, and all 61 games were then won at once; ...Nc6 37 times (25
  won at once). It shut the file itself (...Be7) 9 times.
- **The Black side had a good run**: 81.5%, where the same line scored 71.4% over the 400 Black games of the
  screen and rc8's line 71.5% in its confirmation. v11 opened 1.d4 144 times and walked into the main line 113
  times (56.5% of the Black games; 48 to 58% in the screens), and the 50 games after 1.c4, where no line is
  played, scored 65.0% (rc8's run: 47.6% of 62). With the Black side at its screen value the total would be
  about 71%. That is the fair expectation for a repeat of this run, not 76%.
- One queen was lost early, as Black (pair 135: 3.c4 exd5 4.cxd5 Qa5 5.Nc3 b5 6.e4 b4 7.Nb5 and the search
  took the knight with the queen); none as White (qg lost three in 100 White games, qf eleven).
- The veto read 1,662 scripted moves and refused none. The defence replaced a move in our turns 1 to 12 in 69
  games, which scored 79.0% against 75.6% for the rest.
- Both sides' statistics: v11 lost its king to an attack it did not answer 143 times and walked into one 138
  times; the candidate 29 and 43.

## What this result is and is not

- It is the fourth candidate played against the bar (rc3 70.6%, rc6 69.1%, rc8 76.4%, rc9 76.1%) and the first
  that also keeps its king against the orders that took rc8's (the robustness runs are reported separately).
- The White line was the best of four arms of a 200-game screen and was then changed in three branches on the
  evidence of that screen's games; these 400 games are on fresh seeds and are the first in which the changes
  were played.
- It is a result against our own family. Every line here lives on v11's habits: 1...d5, ...e6 in answer to a
  c-pawn it sees, the e-pawn's retake; 1.d4, 2.d5, 3.e4. A bot without them loses nothing to these lines.

## Limits

400 games resolve about four points either way. One opponent, our own previous build, against which the lines
were chosen. Both bots of a game share a lane; the run had all 64 lanes and the host's load was 8 when it
started.
