# v12-rc9 against the queen order ...d5, ...c6, ...Qa5 (2026-12-06)

Plan `plan.json` (id arena-route-v12-rc9-against-gap-2026-12-06-v1, written before the first game, sha256
ca77bab5...), run `runs/v12rc9-against-gap` on Sketch5, 14:10 to 15:04 UTC, 8 lanes, 180+2, seeds 2880000001+
(used in no earlier study). Candidate `release/v12-rc9` (zip 9dc2aa72...) as packaged against `release/v12-gap`
(zip 4e71d93e...: as Black ...d5, ...c6, ...Qa5, the order that took rc8's king in 30 White games of 30; no line
as White). 30 colour-balanced pairs, all 60 games played, no failure. `score.txt` has the scorer's output and the
sha256 of the rows (711a242e...), the plan and both packages; `games.txt` lists every game with its first moves.

| Colour | Games | Lost at once | Queen lost by ply 16 | Score |
| --- | --- | --- | --- | --- |
| White (qh) | 30 | **0** | 0 | 100% |
| Black (eb) | 30 | **0** | 0 | 41.7% |
| Both | 60 | 0 | 0 | 70.8% [63.3, 78.3] |

"At once" is a king captured within 16 plies. **By the registered rule criterion 4 holds against this opponent:
arm RC lost at once in under 10% of the games of each colour (0 of 30 and 0 of 30).** rc8's line qd lost all 30
of its White games to the same opponent (`runs/v12lines4-against-gap`).

- **White.** The bishop is on d2 before the queen can reach a5, so the check that took rc8's king now loses
  Black's queen: 3...Qa5 4.Bxa5 in 18 games, 3...e6 4.c4 Qa5 5.Bxa5 in 12. All 30 were won. The opponent plays its
  order blind, so this shows the diagonal is shut against this order, not that a thinking opponent gives a queen.
- **Black.** No king and no queen lost, but the games are below even: 41.7% of 30. The opponent has the
  opening defence and retook on d5 with the queen (1.d4 c5 2.d5 e6 3.e4 exd5 4.Qxd5, 13 games, 34.6%; after
  3.c4 8 games, 43.8%). Our view cannot tell 4.Qxd5 from 4.exd5, so eb plays 4...Qa5 in both; after the queen's
  retake the check wins nothing and the queen is out of play. See the gap4 report for the same pattern.
- The veto read 199 scripted moves and refused none. The defence replaced a move in turns 1 to 12 in 10 games.

Limits: 30 games a colour; both sides are our own family; one fixed order.
