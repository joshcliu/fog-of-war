# Goal for v12

Set by the owner on 2026-12-04, after Greek Gift's presentation: **a top-five bot that beats our current v11
70% of the time.** It replaces the v11 goal (60% comfortably against v10 and better than v10 against v9 and v8),
which no v11 build met: the v11 line ended at about 56-57% against v10.

## Where we start

- Submitted v11 is rc12c. Arena on 2026-12-04: 111-28-53 over 192 games (65.1%), rating 1918, rank 9.
- The top five: Greek Gift 2201, Farsight 2094, Knight Vision 2062, duck 2027, Foggy Fischer 1997. Rank five is
  about 80 rating points above us; ranks six to eight sit between 1978 and 1994.
- Greek Gift's talk gives a measured route from our design to theirs (`GREEK_GIFT_TALK.md`): our v11 is their
  week-one state, and the parts we lack were worth about 115 Elo (priced choice at the root), 200 (a non-linear
  opponent model on the heaviest boards), 87 (fresh root boards), 85 against a targeted team (experts mixed in
  online) and 36 (modelling what the opponent believes about us) to them.

## What counts as reaching it

1. **Against v11.** A v12 release candidate scores 70% or more against packaged v11 (rc12c) over 400 games at
   180+2 on Sketch5, both colours, fresh seeds, no forfeit or worker failure, with the lower end of the paired
   95% interval at 65% or above. 70% is about +147 Elo.
2. **No ground lost elsewhere.** On shared seeds the same build is not below v11 against v10, v9 and v8 (200
   games each; v11's marks are about 56% / 63% / 77%).
3. **Top five.** After the owner uploads it, the build's arena rating is at or above the fifth-ranked team's
   (about 2000 today) once it has 100 or more arena games. Uploading is the owner's decision; until then the
   stand-ins are the measures Greek Gift reported for their own bot, read on other teams' games:
   - the true board among the searched boards on 70% or more of turns (v11: among the 256 heaviest on 75-80%
     against top-ten teams, with up to 384 boards searched);
   - the stated chance of losing the king matching how often it is lost (v11: 7.7 to 12.3 predicted where 18 were
     lost);
   - unsafe replies on the walk-in replay set (120 positions) and the king-attack replay set (289) no higher than
     v11's.

4. **Robust (added by the owner on 2026-12-06, after `v12-rc8` met 1 and 2 with a hole in its own line).** The
   build that is handed over must not give games away to an opening it can know about. Against every test
   opponent that plays an unseen-queen order known from the arena or from our own lines, it loses its king
   within 16 plies in under 10% of the games in which that order is played, as packaged; and no scripted move
   of its own is played in a position where our view cannot tell a lost king from a safe one. The test
   opponents, each on registered seeds:
   - `v12-rc3`: 1...c5, 2...e6, 3...exd5, 4...Qa5 as Black; 2.c3 3.Qa4 and 2.Qd2 3.Qe3 4.c4 as White
     (Farsight, Ex Republics);
   - `v12-gap`: ...d5, ...c6, ...Qa5 at move three, or after ...e6 at move four (Magnus RLsen v8, v9);
   - `v12-gap2`: 1...c6 2...Qa5 and 1...c5 2...Qa5 (Magnus RLsen v12);
   - further orders as they are found in the arena's replays or by reading our own lines for squares we do
     not see. A hole found after a build has passed reopens this criterion for that build.

A build that meets 1, 2 and 4 is handed to the owner as the v12 candidate; 3 is then measured in the arena.
`v12-rc8` meets 1 and 2 and fails 4 (it loses its king to `v12-gap`'s order every time): it is not the
candidate any more.

## Route

In the order of `GREEK_GIFT_TALK.md`, one change at a time, each kept only if it gains against v11 on Sketch5:

1. Priced choice at the root. On v11's own roots it does not gain (`runs/v12-priced-choice-v11`: lambda 0.15
   loses about nine points, 0.3 is level); on fresh roots it is in `runs/v12-roots-priced-v11`.
2. ~~An expert for our own family.~~ Dropped on 2026-12-04: a family table adds 0.05 nats and a family opening
   book leaves the belief unchanged.
3. Fresh root boards each move: the largest gain measured so far (+9 points in the other session's study),
   second sample running in `runs/v12-roots-clock-v11`. Moved up from fourth place.
4. A better opponent model on the heaviest boards. The cheap form (weights on the opponent's own last four
   moves) predicts moves better and does nothing for the belief; a model has to use what the opponent has seen
   of our men to separate look-alike boards. Largest piece of work; not started.
5. Modelling what the opponent believes about our hidden pieces.

Not on the route, on their evidence and ours: learned evaluation, more thinking time, a policy network from
scratch, clock reshaping.

## Rules of the road

- All builds and games on Sketch5; nothing on the Mac.
- Every study registered before its first game, with fresh seeds, a parity control on shared seeds, and its
  stopping and decision rules written down; early stops and negative results recorded.
- Judge against v11 first because that is the stated target, then against v10, v9 and v8: a gain against one of
  our own builds has failed to carry over before (the stage-shift clock, the attack credit).
- Uploads to the arena, and anything involving the team token, stay with the owner.

## Where it stands (2026-12-05, 12:30 UTC): not reached

Full account in `GREEK_GIFT_TALK.md`, section "Bottom line".

1. **Against v11: not met.** The best setting found (priced choice 0.3 on fresh roots, packaged as `v12-rc1`)
   scores 52.6% [48.8, 56.1] over 600 games. The 400-game run was not played; the bar is 70%.
2. **Elsewhere: level.** `v12-rc1` minus v11 on shared seeds is +1.8 [-6.0, +9.8] against v10 and -2.0 [-10.5,
   +6.5] against v9; the run against v8 was stopped at 30 games.
3. **Top five: no candidate to upload.** v11 has settled at about 1945 (rank 8 of 60); rank five is at 2037.

Route items as measured: priced choice +3 with zero inside the interval (1), fresh roots -2 (3), the even root
draw 0, credit for unseen attacks negative (the cheap form of 5), clock -2. Item 4 is where the points are (a
what-if that weighs the true board tenfold at the root draw gains 15 points, 61.8%), and nothing we can build in
days moves the true board's share by more than hundredths of a nat. No further run is queued.

## The goal measured (2026-12-05, 16:24 UTC): beyond what any belief can give

Two what-ifs on Sketch5 (1,000 games; the runner tells the worker the true board, which is multiplied in weight
when the 128 root boards are drawn; `results/arena-route/sketch5/v12-truth-lift-v11/` and
`v12-truth-lift-ceiling-v11/`):

| True board's weight | as it is | times 3 | times 10 | times 100 | known outright |
| --- | --- | --- | --- | --- | --- |
| Score against v11 | 46.5% | 56.0% | 61.8% | 72.5% | 73.2% |

- Knowing the opponent's position at every root is worth 73% against v11. That is the ceiling of the belief
  route for this search.
- 70% is at about sixty times the true board's present weight (4 nats): nine tenths of the way to seeing
  through the fog. The best model measured moves it by 0.11 nats; Greek Gift's reported edge over us is 0.65.
- The search-side items of the route are flat (see above), king losses are how lost games end (3.6 points of
  score if every one were avoided at the position's value), and draws are level games.

So criterion 1 cannot be met by a bot that plays in the fog with this search, and no candidate is proposed for
upload. v11 stays. What a next version could honestly aim at is the size of the measured levers: a few points
against v11 from a better opponent model (0.1 to 0.6 nats is 2 to 10 points), not twenty.

## The criteria as played (2026-12-05, 18:28 UTC)

Every registered run for the one real candidate, `v12-rc1` (fresh roots, priced choice 0.3), is now played:

| Criterion | Result | Met |
| --- | --- | --- |
| 70% or more against submitted v11 over 400 games | 156-63-181, 46.9% [42.4, 51.6] (50.3% [47.5, 53.2] over all 1,000 games of the setting) | no |
| Not below v11 against v10 | +1.8 [-6.0, +9.8] on shared seeds | level |
| Not below v11 against v9 | -2.0 [-10.5, +6.5] | level, at the edge of the rule |
| Not below v11 against v8 | -2.2 [-10.2, +5.5] | level, at the edge of the rule |
| Ready to upload as a top-five candidate | not above v11 anywhere | no |

No candidate is proposed for upload. The only route on record that would lift the score against v11 by tens of
points is an opening trap book that exploits our own family and does nothing in the arena; it is not built and
is the owner's call.

## The bar reached by opening lines (2026-12-05, 21:00 UTC)

The last sentence of the section above is out of date on both counts. The unseen-queen lines are not an exploit
of our family only: Farsight v53 (rank 3) wins a fifth of its arena games with them (35 of its latest 176 games
within 12 plies, against ten teams, three of its four games against us), and Magnus RLsen (rank 5) beat
Farsight twice the same way. So the lines were built, as a switch in the wrapper, and screened against v11
(`results/arena-route/sketch5/v12-lines-screen-v11/REPORT.md`).

`v12-rc3` = submitted v11's worker, engine and model files, byte for byte, with the wrapper playing three lines
(`FOW_OPENING_LINES=1`; with 0 the package plays as v11):

| Criterion | Result | Met |
| --- | --- | --- |
| 70% or more against submitted v11 over 400 games | 250-65-85, **70.6%** [66.6, 74.8], no failure (`v12-rc3-confirm-v11`) | yes, by one win |
| Not below v11 against v10, v9, v8 | RC minus V11 (lines off) on shared seeds, 400 games each: +24.8 [+16.5, +32.5], +17.5 [+10.2, +24.8], +5.2 [-2.0, +12.5] | yes |
| Ready to upload as a top-five candidate | zip check passed, but a fault in the wrapper was found afterwards (below) | **no** |

What the pass rests on: 194 of the 400 games were won within ten plies; the other 206 scored 43%. It is a
result against our own previous build, reached with lines chosen against that build. The worker, and with it
everything measured in the sections above, is unchanged: the belief route is still closed, and `v12-rc3` is
v11 in every game in which a line does not spring.

What `v12-rc3` lacks is a defence against the same lines. That is a worker change (fast68) which keeps the king
in 30 of 30 replayed decisions where v11 keeps it in 11 (`v12-opening-defence-replay`); its cost against an
opponent that plays no such lines is being measured (`runs/v12-defence-cost-v11`).

## The fault in `v12-rc3`, and `v12-rc6` (2026-12-05, 23:55 UTC)

`v12-rc3` met the first two criteria as registered and fails the third. Its wrapper plays a scripted move
without the worker's king check, and line q (1.d4, 2.Qd2, 3.Qe3, 4.c4) leaves the a5-e1 diagonal open for two
moves: against 1...c5, 2...e6, 3...Qa5 it lost thirteen games in thirteen in seven plies
(`results/arena-route/sketch5/v12-rc4-against-rc3/REPORT.md`). None of v11, v10, v9, v8 plays that; Farsight and
Ex Republics do. The criteria were written against our own family and could not see it, which is a fault of the
criteria as much as of the candidate: "ready to upload" now includes a run against an opponent that plays lines.

`v12-rc6` is the repair, on a new worker and wrapper and judged on fresh seeds: worker fast69 (the opening
defence; the king check's reading of a proposed move), a wrapper that plays a scripted move only if that reading
is within 0.03 of the safest move's, line q only against 1...d5. Its runs, all registered before their first
game: 400 games against v11 (bar 70%), the three checks, and 300 games against `v12-rc3` in three arms (as
packaged; lines off; lines and defence off) with the rule that it loses at once in under 10% of its games.
It is a second try at a bar the first cleared by one win; both results are reported together.

## `v12-rc6` missed the bar, `v12-rc8` cleared it (2026-12-06, 02:05 UTC)

`v12-rc6` (the repair of rc3: same lines, opening defence, line veto) scored **69.1% [64.9, 73.2]** over its 400
registered games against v11: 276.5 points where 280 were needed. Not passed, not offered. Its 300 games against
`v12-rc3` did what the repair was for: it lost at once in 0 games of 100 as packaged and in 0 of 100 with its
own lines off, where v11's play lost 46 of 100 (`results/arena-route/sketch5/v12-rc6-against-rc3/`).

The two 400-game runs (rc3, rc6) agreed that White's line q scores ten points more than a3 against v11 (75% of
192 games, 64% of 208). `v12-rc8` is rc6 with another wrapper only: White plays line q in every game, with two
added branches (5.d5 after 4...dxc4 when Black's pawn is on e6; 3.dxc5 when Black's pawn is seen on c5), Black
plays line e without the queen sortie when a piece retakes on d5. `v12-rc7`, an intermediate build, was
withdrawn after its smoke and never played a registered game.

| Criterion | Result for `v12-rc8` | Met |
| --- | --- | --- |
| 70% or more against submitted v11 over 400 games | 285-41-74, **76.4%** [72.1, 80.5], no failure, no game lost at once (`v12-rc8-confirm-v11`, seeds 2846000001+) | **yes** |
| Not below v11 against v10, v9, v8 | RC minus V11 (lines and defence off) on shared seeds, 400 games each, no failure: v10 **+26.0** [+18.8, +33.2], v9 **+25.5** [+17.8, +33.2], v8 **+5.5** [-1.8, +13.0] (seeds 2848000001+, 2850000001+, 2852000001+) | **yes** (v8: positive, interval includes zero) |
| Ready to upload as a top-five candidate | zip check passed (41d54c7d...); against the line-playing `v12-rc3` lost at once in 0 games of 100 as packaged and 0 of 100 with lines off, where v11's play lost 42 (seeds 2854000001+); zip copied to `dist/fogitos-v12-rc8.zip` and its sha256 checked | **yes**, as a candidate: the upload is the owner's |

Three candidates have been played against the first criterion (70.6%, 69.1%, 76.4%) and all three are reported.
rc8's lines were chosen on the earlier runs' games; its 400 games are on fresh seeds, and its margin (25.5 points
of 400) is several times what choosing the best of three could add.

**All criteria met on 2026-12-06, 04:24 UTC** (last run: the check against v8). What the table does not say:
every opponent above is one of our own versions, so none of this is an estimate for the arena; rc8 always opens
1.d4 and has one line a colour; one gap in the White line is known and open (1.d4 d5 2.Qd2 c6 3.Qe3 Qa5 4.c4
loses the king; seen in no arena game read). The full reading is the Bottom line of `GREEK_GIFT_TALK.md`.

## Robustness added to the goal (2026-12-06, 09:30 UTC)

The owner's reading, which is also mine: the lines exploit v11 as intended (76.4%), and what is left is to
make the build that plays them safe against the same kind of play. Criterion 4 above is new. `v12-rc8` fails
it: against `v12-gap` its White line lost the king in every White game played so far
(`runs/v12lines4-against-gap`, running). The repair in test puts a bishop (or knight) on d2 before the c-pawn
moves; `runs/v12lines4-screen-v11` measures what that extra move costs against v11. The next candidate is
`v12-rc9`: it has to meet 1 and 2 again on fresh seeds, and 4 against all three test opponents.

## `v12-rc9` meets all four criteria and is live (2026-12-06, 20:10 UTC)

`release/v12-rc9` (zip sha256 9dc2aa728b3177fb676838c38b0f4171b88ae9570d96d83de561d51c3e4e50e1, copy in
`dist/fogitos-v12-rc9.zip`): rc8's files with wrapper `player_rc9.py` (White line qh, Black line eb) and
`FOW_LINE_GUARD=1`. Every run below was registered before its first game, on fresh seeds, and played to the end
without a failure: 2,060 games.

| Criterion | Result for `v12-rc9` | Met |
| --- | --- | --- |
| 1. 70% or more against submitted v11 over 400 games | 281-47-72, **76.1%** [72.2, 80.2], no game lost at once (`v12rc9-confirm-v11`, seeds 2870000001+) | yes |
| 2. Not below v11 against v10, v9, v8 | RC minus V11 (lines and defence off) on shared seeds, 400 games each: v10 **+22.3** [+14.5, +30.2], v9 **+22.3** [+14.0, +30.5], v8 **+7.0** [-1.5, +15.0] | yes |
| 3. Ready to upload as a top-five candidate | zip check passed; 64-game smoke clean | yes |
| 4. King lost within 16 plies in under 10% of games against every test opponent playing a known unseen-queen order, as packaged | 0 games of either colour against rc3 (100 games), gap (60), gap2 (60), gap3 (60), gap4 (60); the dry run of both lines against 25 orders never leaves the king capturable while a line plays | yes |

The owner had rc9 uploaded by another agent at about 15:05 UTC on 2026-12-06, before the checks and the
robustness runs had finished, and said afterwards that the checks were no longer needed; they had finished by
then and are reported. The arena shows Fogitos on version 12, and that version's moves are rc9's (1.d4 d5 2.Qd3
e6 3.Bd2 in game 5a1tokv4). Its first 23 arena games: 16-5-2, 80.4%, performance rating 1989 [1887, 2145]
against v11's 1941 [1892, 1991]; rating 1932, rank 9, rank five at 2036. That is too few games to call.

What the criteria do not cover, and where the next gains are looked for (the owner, 2026-12-06: "we should just
think of more ways to improve it"): every score above is against our own versions; the Black line scores 38.9%
of 90 games against test opponents that have the defence; White has a line only after 1...d5; and the bot is
recognisable by its first-move time, which Farsight uses to pick its line. The log's Bottom line has the detail.
