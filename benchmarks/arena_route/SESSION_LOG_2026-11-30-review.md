# Review of the follow-up agent's experiments, 2026-11-30 about 21:50 UTC

Written by the session that produced `SESSION_LOG_2026-11-29.md` sections 1-9, at the owner's request to look at
what the other agent is running and whether it is on the right path. Sources: that log's later entries,
`rc13_followup/README.md`, `rc13_followup/clock/README.md`, `rc13_followup/overnight_attack_clock/final-results.md`,
and the live ledgers on Sketch5.

## What is running

`runs/rc13-clock-validation-20261130-v1`: 2,000 games on up to 64 lanes (the whole host; load average 233 at
the time of this review). RC13 with up to half a second more search on every move against stock RC13 (400
games), and each of the two against v10 (400), v9 (200) and v8 (200). At 977 finished games:

| | Stock RC13 | RC13 + 0.5 s |
| --- | --- | --- |
| Direct, + 0.5 s against stock | - | 94 / 195 (48.2%) |
| vs v10 | 111.5 / 195 (57.2%) | 102.5 / 196 (52.3%) |
| vs v9 | 52 / 97 (53.6%) | 55 / 98 (56.1%) |
| vs v8 | 70 / 97 (72.2%) | 79 / 99 (79.8%) |

Queued behind it: `rc13-clock-solver-share` (1,200 games on how long the solver waits after each update).

## Results from the night that matter

- Castling evaluation crash, inherited by v10, v9 and v8 (one forfeit in 1,287 games): repaired, zip
  `dist/fogitos-v11-rc13-castling-fix.zip`.
- Stage-shift clock T2 (registered in section 9): final 55.0% [49.5, 60.2] over 200 games against stock RC13,
  one forfeit from the castling crash, lowest final clock 22 s. T3 49.0% with a lowest clock of 4 s: rejected.
- Packaged RC12: 54.2% [48.0, 60.8] vs v10 (200), 59.5% vs v9 (100), 80.5% vs v8 (100).
- Stock RC13 pooled over every run so far: vs v10 332 / 587 (56.6%; 122/200 on the first day, 98.5/192 in the
  night's control arms, 111.5/195 in the current run); vs v9 349.5 / 597 (58.5%); vs v8 158.5 / 221 (71.7%).
  The 61.0% of the first confirmation has not held up; RC13 is about six or seven points above v10, not eleven.
- Correction to section 9 and to the clock brief: the 118 "v10" arena games were 70 of v10, 44 of v9 and 4 of v8.
  The 53.5 s move was v8's. v10's longest move is 8.7 s and its median final clock 71.5 s.
- About 25 ideas closed without a gain, among them the self-made-risk king rule (idea 22), taking the safer move
  at the first king-risk warning (-6 points over 80 starts), a material-dependent attack credit (-10 against
  v10), the quiet-trap leaf value (-15), cheaper-piece captures, a small-belief tactical check, opponent typing.
- Arena, public leaderboard: v10 is still the live version, 170-33-101 over 304 games, rating 1914, rank 8.

## Assessment

1. The run now holding the whole host tests the weakest clock idea with the largest sample. Half a second on
   every move lands mostly in the opening (+0.47 s on moves 1-10, +0.08 s on moves 21-30 in its own audit), where
   searches change their mind least. At half-way it shows no effect (weighted field difference about zero, direct
   48%). The idea with evidence, T2, was shelved after a 24-game transfer screen.
2. Screens of 24 games an opponent with bars of 16 or 17 points, or 33 of 48, can only pass a change worth twelve
   points or more. None of the open ideas is that large, so the bars reject everything, including what may be
   worth three to five points. A change is better judged against the same build (50% is no effect) over 200
   games, as T2 was.
3. The 70% target against v10 sets those bars. The best build is at about 57%, and tuning against v10 has not
   carried over: attack credit is about +2 against v10 and -9 against v8 relative to RC12.
4. Everything is being built on RC13. On the numbers above RC12 is its equal against v10 and v9 and nine points
   better against v8; the base should be decided on shared seeds before more is stacked on it.
5. Clock experiments at a load average above 230 measure search under contention; half a second of wall time is
   not half a second of search when other jobs share the cores. Results should be read with the load at the
   time, and the host is shared with other users.
6. Nothing has been tested where it counts. v10 is still live; no v11 build has played an arena game.

## Suggested changes

- Let the validation finish: it is half done and leaves a 400-game stock RC13 baseline.
- Replace the queued solver-wait study with (a) T2 in the same direct-plus-field format and (b) castling-fixed
  RC12 against castling-fixed RC13 on shared seeds against v10, v9 and v8.
- Screen fewer ideas, each at 200 games against the base build; confirm one at a time.
- Cap the lanes while other users have the host loaded.
- The owner's call: whether to upload a castling-fixed v11 build and let the arena be the test.

## Follow-up queued by this session, 22:00 UTC

The goal (60% comfortably against v10, better than v10 against v9 and v8) is still open. The one change since
rc12 with a positive result at 200 games is the stage-shift clock, so it is now played where the goal is
measured. Registered: `release/plan_candidate_t2_{v10,v9,v8}.json`, runs `runs/candidate-t2-{v10,v9,v8}`, seeds
2760000001+, 2762000001+, 2764000001+ (next free block 2766000001).

- Package: `release/v11-rc13c`, an unchanged copy of the other session's castling-repaired rc13 (worker sha256
  c4a76374...25ac).
- Arm T2: that build with the stage-shift clock. Arm R12T2: the same without attack credit (rc12's settings).
- 200 games an arm against v10, 100 an arm against v9 and against v8; 800 games on at most 24 lanes.
- It starts only when `runs/rc13-clock-validation-20261130-v1/decision.json` exists (the other session's run was
  at 977 of about 2,000 games) and takes only lanes that are idle (`--busy-limit 0.35`), so it does not slow that
  run. It will then share the host with the other session's queued solver study.
- Rule: an arm at 60% or more against v10 with no time forfeit and a lowest final clock above 10 s, above 64.2%
  against v9 and above 73.2% against v8, goes to a second, fresh sample (200 more against v10, 100 more against
  each of v9 and v8) before it is called a release candidate.
- Expectation, stated before play: about 61 / 63 / 76 for T2 and 59 / 64 / 83 for R12T2 if the clock gain carries
  over in full. Neither is sure to clear all three marks.

## Result of the candidate study, 2026-12-01 06:30 UTC

All 800 games finished with no failure and no time forfeit (`results/arena-route/sketch5/candidate-t2-v10/report.txt`).

| Castling-repaired build | vs v10 (200) | vs v9 (100) | vs v8 (100) |
| --- | --- | --- | --- |
| rc13, stage-shift clock (arm T2) | 55.5% [48.8, 62.0] | 68.0% | 74.5% |
| rc12 settings, stage-shift clock (arm R12T2) | 53.8% [47.8, 59.8] | 63.0% | 73.5% |
| rc13, shipped clock (other session, same seeds) | 57.8% | 56.5% | 77.5% |
| rc12 settings, shipped clock (other session, same seeds) | 57.0% | 66.5% | 73.0% |

- Neither arm reached the registered 60% against v10; no second sample is played.
- The stage-shift clock does not help against the three older releases: -2.7 points against v10, +4.0 against v9,
  -1.2 against v8 (weighted -0.7 [-5.4, +3.9]). Its 55.0% against the same build did not carry over, and the
  expectation I wrote down before play was wrong.
- The other session's 2,000-game validation of half a second more on every move ended at 49.5% against the same
  build and -2.2 points [-6.4, +2.1] against the field: no effect.
- Pooled, castling-repaired or not: rc13 56.8% of 600 against v10 (shipped clock, repaired worker), rc12 settings
  55.6% of 400; against v9 rc12 settings 63.0% of 200 and rc13 58.4% of 897; against v8 rc12 settings 76.8% of 200
  and rc13 74.0% of 521.
- New check, `analysis/opening_scores.py`: over 1,259 games against v10 the v11 builds score 59.2% as White and
  50.8% as Black, and their choice of first move makes no measurable difference (d4 59.7% of 433, c4 58.7% of 172;
  as Black d5 50.2% of 521, c5 52.4% of 105). No opening lever.
- New package: `dist/fogitos-v11-rc12c-castling-fix.zip` (sha256 e52e9c33...97ad), the castling-repaired rc13
  package with the attack credit off; it passes the arena-style zip check.

Reading: after roughly 9,000 test games across both sessions the v11 line is six to seven points above v10 and no
tested change adds to that. The goal of 60% comfortably against v10 is not met and nothing in hand is likely to
meet it. Against v9 and v8 the rc12 settings are level with or above v10's own marks; rc13 is below against v9.

## How games against v10 are decided, and ideas for the next candidate (2026-12-01)

The owner's target, restated on 2026-12-01: consistently better than v10, 65 to 70%, and better than v10 against
v9 and v8. Asked for a brainstorm before the next build. Two new measurements on the games already played.

**Material decides, and conversion is not the problem** (1,200 games of v11 builds against v10):

| How the game stood at the end | Games | Result |
| --- | --- | --- |
| We were 3+ points ahead | 389 (32%) | 381 wins |
| We were 3+ points behind | 300 (25%) | 285 losses |
| Within 2 points | 511 (43%) | 111 wins, 310 draws, 90 losses |

A lead of three points held for ten plies wins 96% (281 of 292). 27% of all games are draws, 318 of 323 by
threefold repetition. One or two points ahead we still draw 42% (53 of 126) and win 60 against 13 losses; one or
two behind we draw 44%. The whole 55% comes from winning the material race 389 to 300.

**How the material is lost** (800 games; exchanges costing two or more points, per 100 games, ours | v10's):

| | Ours | v10's | Share of our games lost on material that start this way |
| --- | --- | --- | --- |
| Our man had just captured there, taker unseen | 23.0 | 28.4 | 31% |
| Had just moved there, taker unseen | 14.0 | 16.9 | 23% |
| Stood there, attacked by the taker's last move, unseen | 10.5 | 9.2 | 8% |
| All | 57.1 | 63.6 | (30% have no single exchange) |

Capturing into a recapture we could not see is the largest single cause on both sides.

**Method lesson.** The stage-shift clock scored 55% against the same build and nothing against the field. A test
against our own build does not predict results against other opponents; candidates should be judged against
v10, v9 and v8 directly, with the unchanged build on the same seeds.

**Ideas, with the size I expect.**

1. Recapture check (about +2 to +4 against v10). Before playing a capture or a move onto a contested square,
   work out the exchange on that square exactly on every board of the belief, by weight and by count, as the
   king check does for the king, and re-read the move when the search's own boards understated the loss. It
   targets the two largest causes above (54% of the games we lose on material).
2. Repetition by material (about +2). Refuse to repeat when level or ahead, where decided games go our way 55%
   and 82% (one or two points up); keep repeating when behind. The other session's blanket rule failed a replay
   grade; this conditioned version has not been played.
3. Engine-term scale that adapts to the opponent (about +1): weigh scales 1 to 4 by how well each predicts the
   opponent moves we see.
4. Base: rc12's settings. Attack credit is +1 against v10 and unresolved elsewhere; without it the build is
   simpler and level with or above v10's marks against v9 and v8.

Together these could reach about 60 to 62% against v10. I see no honest route to 65-70%: the two that exist are
fitting the belief to v10's own move habits, or breaking v10's belief with an odd opening (it has no repair and
scored about 20% when that happened). Both raise the number against v10 and say nothing about other opponents.
For reference, v10 beat v9 by 64% in tests and performed no better than v9 in the arena.
