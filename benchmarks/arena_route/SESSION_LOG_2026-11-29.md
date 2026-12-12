# Fogitos arena route: log of 2026-11-29, open runs, ideas and plan

Written at about 18:20 Sketch5 time (17:20 local) on 2026-11-29, with tests still running. Everything here is
uncommitted work in the `research/arena-route` worktree and in `/mnt/md0/jcliu/fow-arena-route` on Sketch5.
Nothing was uploaded to the arena; uploads stay with the owner.

## 1. Where things stand

Goal set by the owner: a v11 candidate that scores at least 60% comfortably against v10 and better than v10
against v9 (64.2%) and v8 (73.2%). **Not met yet.**

| Build | vs v10 | vs v9-rc3 | vs v8-rc2 | Status |
| --- | --- | --- | --- | --- |
| v10-rc19 (uploaded) | - | 64.2% (200) | 73.2% (200) | live in the arena, rank 10, 62.9% over 97 games |
| v11-rc2 = v10 + belief repair | 52.6% [48.5, 56.6] (400) | 60.0% (200) | 79.0% (200) | confirmed, zip in `dist/`; the safe small upgrade |
| v11-rc12 = rc2 + engine values in the belief, doubled terms | not played as packaged | - | - | zip in `dist/`, passes the zip check; evidence is offline (section 4) |
| v11-rc13 = rc12 + attack credit 0.3 | 61.0% [55.2, 66.8] (200) | 53.5% [46.0, 62.0] (100) | 70.5% [62.5, 79.0] (100) | zip in `dist/`, passes the zip check; beats v10, loses ground against v9 |
| rc13 + stricter king check (arm K2) | 39.6% (24) | 70.8% (12) | - | running, far too early; 48.9% (45) against rc13 itself |

Zips: `dist/fogitos-v11-rc12.zip` (sha256 0644b9e6...35f6), `dist/fogitos-v11-rc13.zip` (sha256 7eae093c...dade),
`dist/fogitos-v11-rc2.zip` (36042d45...b685).

## 2. What was done today, in order

1. **Overnight and morning (before the top-ten review).** Confirmed v11-rc2. Tried and dropped, all against v10:
   v11-rc1 (attack credit 0.15 + faster clock + repair: 54.9% but below v10 against v9, v8, v7), deeper engine
   leaf values (49.6%), engine values in the belief at fitted weights (rc7: 51.8% over 171), a deep check of the
   chosen move (minus 11 points), mid-game unpredictability (55% / 41% against 54%), three stealth openings
   (junk 58% / 53%, hippo 49% / 30%, develop-once 54% / 49%). Arena check: v10 is not clearly below v9.
2. **Stealth plus attack credit screen** (`runs/stealth-attack-screen`, 360 games): 49.2% without credit, 48.3%
   with 0.15, 61.2% [52.5, 69.2] with 0.3. First arm of this work to show 60%.
3. **Top-ten review** at the owner's request (32 of our arena games; `results/arena-route/arena-2026-11-29/top10/`).
   New scripts `analysis/arena_fetch.py`, `arena_review.py`, `arena_sides.py`, `arena_belief_join.py`,
   `arena_belief_report.py`. Replayed our belief through the games (plain, engine values, doubled engine values)
   and replayed 14 turning-point decisions six times each on v10 and on the engine-values build.
4. **Field download**: 1,128 games the top-20 teams played against each other at their live versions
   (`analysis/arena_fetch_field.py`, public API, both teams top 20). Cross-team table `analysis/arena_teams.py`
   (`results/arena-route/arena-2026-11-29/field/teams.txt`).
5. **Refit check** of the move model on those games (`runs/policy-v3`): nothing to gain, model kept
   (`results/arena-route/sketch5/policy-refit-2026-11-29/`).
6. **Worker fast54**: `FOW_KING_COUNT=c` (king check reads risk as the larger of the weight share and c times the
   plain share of boards). Packages `release/v11-rc12`, `release/v11-rc13`.
7. **Attack-credit confirmation** (`runs/attack-confirm-{v10,v9,v8}`, archived with report): arm A3 = rc13's
   settings, results in the table above; the stealth arm was stopped early at 50.7% of 72 games.
8. **Mechanism check** `analysis/study_sides.py`: both sides of study games measured like arena teams.
9. **Walk-in replay set** (`decision_bench/walkin_cases.py`, `walkin_report.py`): 120 positions from other teams'
   games lost by a move that put an unattacked king within reach of a top-20 team's unseen man.
10. **King-check study** started (section 3).

Mishaps, both repaired and recorded: a refit script wrote through an old symlink in `runs/policy-v2` and
overwrote `runs/policy-v1/arena.meta.tsv` (restored, byte-identical to a fresh rebuild; the script now refuses to
overwrite); restarting game runners replayed 18 games (counted once, first to finish, in `study_score.py`).

## 3. Running now, and how to read it

All on Sketch5 under `/mnt/md0/jcliu/fow-arena-route`, started about 17:55 host time; they finish on their own.

| Run | What | Size | Read with |
| --- | --- | --- | --- |
| `runs/king-caution-h2h` | K2 (rc13 + `FOW_KING_COUNT=1` + `FOW_KING_AVERSION=1`) against rc13 | 200 games, about 19:15 | `src/study_score.py RUN`, `src/study_sides.py RUN` |
| `runs/king-caution-v10` | K2 against v10-rc19 (rc13 itself: 61.0%) | 200 games, about 20:30 | same |
| `runs/king-caution-v9` | K2 against v9-rc3 (rc13: 53.5%, v10: 64.2%) | 200 games, about 20:30 | same |
| `runs/walkin/{v10,rc12,kc,rc13,rc13k2}` | walk-in set, 120 cases a build | about 19:30 | `src/walkin_report.py runs/walkin v10 rc12 kc rc13 rc13k2` |

State at 18:15: K2 48.9% of 45 against rc13, 39.6% of 24 against v10, 70.8% of 12 against v9 (no reading yet).
Walk-in set: unsafe replies v10 22 of 49 (45%), rc12 17 of 49 (35%), board-count risk alone 20 of 49 (41%);
rc13 9 of 18 (50%), rc13 with K2 5 of 18 (28%). Plans: `release/plan_king_caution_{h2h,v10,v9}.json`.
Seeds used so far run up to 2750000001+; the next free block is 2752000001.

Decision rule I registered: K2 goes into the next candidate if it scores 55% or more against rc13 without
losing against v10. If K2 is below rc13 against v10 by more than about five points, it does not.

## 4. Findings worth keeping

- **Top games are decided by kings, not material.** In the 1,128 field games every team leaves about three men a
  game where two or more points can be won and takes about 87% of the other side's at once. What differs:

  | | Unseen king attacks made a game | King steps onto a square attacked only by unseen men | Share of such attacks on it survived |
  | --- | --- | --- | --- |
  | Greek Gift (1) | 1.08 | 0.2% (2 of 864) | 82.5% |
  | Farsight (2) | 1.18 | 2.0% | 87.5% |
  | Knight Vision (3) | 1.39 | 2.4% | 80.2% |
  | duck (4) | 0.92 | 1.3% | 69.3% |
  | Fogitos v10 (10) | 0.66 | 3.6% (23 of 633) | 77.9% |

  25 of our 51 lost kings against top-20 teams were walk-ins. Against the top ten specifically we walk in on 6.0%
  of king steps and they on 1.2%, with the same share of secretly attacked squares around both kings (14% / 13%).
- **Our belief understates king risk.** Over our 32 top-ten games its chances that our move loses the king add up
  to 7.7 lost kings; 18 were lost. With doubled engine values 12.3; taking the larger of the weight share and the
  plain share of boards on top of that, 17.4. Engine values also put the true board among the 256 heaviest on
  80.1% of our turns instead of 74.7%.
- **The move model is not out of date.** Shipped table 1.50 times even on 10,065 held-out live-version moves,
  refit 1.52; per team alike, Team 319 (never fitted) included.
- **Attack credit 0.3 beats v10 and is not a general gain.** Scores in section 1. It raises the unseen attacks we
  make against v10 from about 0.48 to 0.69 a game. But opponents parry them more often than they parried rc2's:

  | Opponent | rc2: attacks made, survived by opponent | rc13 settings: attacks made, survived by opponent |
  | --- | --- | --- |
  | v10 | 0.48 a game, 75% | 0.69, 80% |
  | v9 | 0.62, 67% | 0.54, 74% |
  | v8 | 0.83, 67% | 0.91, 81% |

  A flat credit pays for any unseen attack, including ones the opponent's natural moves escape. Kings caught per
  game by such attacks fell against v9 and v8.
- **Part of rc13's gain against v10 is defence, probably from engine values.** It survived 91% of v10's unseen
  attacks (rc2: 78%). rc12, which has the engine values without the credit, has never been played as packaged.
- **The stealth opening adds nothing** once attack credit is on (57.3% over 192 games against 61.0%).
- **v10 repeats some mistakes every time in replay**: queen or rook taking a "free" man that is defended (three
  cases, 6 of 6 each), a knight for a pawn beside the king, a pawn move that opens a line to its king. Recapture
  after such grabs came twice as often as the belief said in the 5-40% band (10 of 24, 5 predicted).
- **Local opponents are one family and behave like rock-paper-scissors.** A change can be plus eight against v10
  and minus seven against v9. A single opponent is not a safe yardstick.

## 5. Ideas

Ranked by how much the evidence above supports them. Each has the cheapest test I can think of.

### Attack: catch more kings

1. **Model-based attack credit (my first choice for the next build).** Replace the flat 0.3 by the move model's
   own probability that the opponent's reply leaves its king capturable on that board: the table already has a
   feature for "this move leaves the mover's king capturable, by a seen man or only by unseen men", fitted on
   840,000 arena moves. This pays for attacks in proportion to how often real bots fail against them, and it
   covers both cases at once: an unseen attack they do not answer, and a square beside their king that we cover
   and they may step onto. It should fix the quality drop seen above. Cost: opponent moves must be listed for
   leaf boards where our men touch the enemy king's zone; a bitboard pre-test skips the rest. Test: worker
   fast55, 200 games each against v10, v9, v8 and rc13.
2. **Credit that depends on the score.** Larger when behind (4 of our 12 wins over top-ten teams came from level
   or worse material, and a lost position has nothing to protect), smaller when well ahead. One extra setting.
3. **Flat credit 0.2** as a cheap arm beside 1, to see whether the v9 loss shrinks faster than the v10 gain.

### Defence: stop walking in

4. **The stricter king check (K2)**, running. If the games disagree with the walk-in replays, try the two halves
   apart: board-count risk alone did nothing on 49 walk-in cases, so the aversion is doing the work.
5. **A fitted risk model.** Replay our belief through the 1,128 field games from both seats (`belief_check
   --risk`, about 250 lost kings) and fit the chance of losing the king on the weight share, the board share,
   the share on the search boards, material and stage. Use that number in the king check instead of a hand rule.
   Offline, a few CPU-hours.
6. **A hard floor.** Never play a move whose chance of losing the king is above X when one below X/5 exists
   within Y of its value; X and Y tuned on the walk-in set and the king-attack set (289 cases). Greek Gift's 0.2%
   looks like a rule of this kind, not like better guessing.
7. **Choice among lost moves.** When every move is valued near the bottom the search's pick is arbitrary (seen in
   replay, strategy weights all zero). Break ties by lowest king risk, then by the opponent's chance to blunder.
   When behind by three or more, 15% of our king steps are fatal against the top ten; theirs, 3%.
8. **Fog-aware king shelter.** Greek Gift faces 0.41 unseen king attacks a game, we face 0.73. The engine's king
   safety knows nothing about what we can see. A leaf term for how many lines into our king's zone are fully in
   view (so an attacker arriving there would be seen) is the missing piece of evaluation.
9. **Look before stepping.** Prefer, among near-equal moves, one that brings the lines into a square into view
   before the king goes there.

### Belief

10. **Play rc12 as packaged** against v10, v9 and v8 (200, 100, 100). It is the one candidate with only offline
    evidence, and it separates what engine values earn from what the attack credit earns.
11. **Opponent typing during the game.** Top bots follow the engine about twice as closely as the average arena
    bot. Keep three or four copies of the engine-term scale (0, 1, 2, 3) and weigh them by how well each predicts
    the opponent moves we can see; the belief then adapts to who we are playing.
12. **Opponent recognition from the opening.** Bots repeat their openings and the book is keyed on views; the
    first six moves often identify the team. A per-team table or book could then replace the general one. Check
    offline first: how much better does a table fitted on one team predict that team than the general table?
13. **Risk from dropped boards.** The belief keeps the 100,000 heaviest boards; king risk on the rest is
    invisible. Carry a cheap per-square "some dropped board had an attacker here" mark through the trim.

### Search and material

14. **Use the clock.** We finish with a median 68 s unused; Greek Gift and Team 319 spend 5.0 s a move, we 4.0.
    Reserve 20 / share 14 showed +4.1 [-2.1, +10.5] in the v11 screen. One arm on the final candidate.
15. **A piece check like the king check.** Measure over the whole belief the chance that the piece just moved is
    taken for a net loss, and re-read the move; the old decision layer (`FOW_LAYER_HANG`) has the plumbing and
    was judged before engine values existed. Targets the queen and rook grabs.
16. **Deep-check veto** (fast49), built and never played.

### How we judge

17. **Leading indicators.** Unseen attacks made, share survived and walk-in rate settle within about 50 games,
    far sooner than a win rate. `study_sides.py` gives them for test games, `arena_teams.py` for arena games.
18. **A pool of sparring partners** instead of v10 alone: v8, v9, v10, rc13 (a hunter), and a new "model bot" that
    simply plays moves drawn from the fitted move model, which is the closest thing we have to the arena's field.
    Judge candidates on the pool average with a floor on each member.
19. **More replay sets from other teams' games**: grabs of a defended man, and positions where a top team made
    an unseen king attack (does our bot find one?).
20. **The arena as the test.** One day of games gives a performance rating to about plus or minus 70 points
    (`analysis/arena_record.py`); together with 17 it would show quickly whether rc13's extra attacks carry over.
    Whether and what to upload is the owner's decision.
21. **Scout Greek Gift and Knight Vision.** Greek Gift scores 83% inside the top 20. Knight Vision moves in 0.3 s
    and still makes the most unseen attacks, so its hunting is cheap rules or a learned policy, not deep search.
    Their 138 and 123 downloaded games can be mined for the patterns (which piece, from where, how early).

## 6. Plan for the next session

1. Read the three king-check runs and the walk-in replays (section 3); archive them under
   `results/arena-route/sketch5/`; apply the decision rule. If K2 holds, package rc14 = rc13 + K2.
2. Start rc12 as packaged against v10, v9, v8 (idea 10).
3. Build fast55 with the model-based attack credit (idea 1) and the lost-position tie-break (idea 7); screen
   against v10, v9, v8 and rc13 at 200 games each, with flat 0.2 beside it (idea 3).
4. Offline in parallel, no game lanes needed: fitted risk model (idea 5), per-team table check (idea 12),
   Greek Gift and Knight Vision patterns (idea 21).
5. Confirm the best combination at 400 games against v10 and 200 each against v9 and v8, king-attack replays and
   walk-in set beside it, zip check, copy to `dist/`.

A candidate is ready for the owner when it is at 60% or more against v10 with the interval above 55%, not below
v10's marks against v9 and v8 by more than noise, and no worse than rc2 on the two replay sets.

## 7. Where things are

- Local: `benchmarks/arena_route/` (`analysis/`, `decision_bench/`, `move_policy/`, `fast_eval/prepare.py` up to
  fast54, `release/settings_v11_rc12.json`, `settings_v11_rc13.json`, plans `plan_*.json`), results in
  `results/arena-route/sketch5/` and `results/arena-route/arena-2026-11-29/`, zips in `dist/`.
- Sketch5: workers `v7-fast54`, packages `release/v11-rc12`, `release/v11-rc13`; runs named above; field games
  `runs/policy-v3/field.jsonl.gz`; walk-in cases `runs/walkin/cases.jsonl.gz`.
- The 1,128 field games are saved, packed, in `results/arena-route/arena-2026-11-29/field/field-games.jsonl.gz`
  (and on Sketch5). The 80 replays of our own games are only in the session scratchpad and can disappear; their
  list and the analysis outputs are in `results/arena-route/arena-2026-11-29/top10/`.

## Follow-up after the handoff

Joshua raised the primary target to 70% against submitted v10, with results against v9 and v8 reported separately. The [follow-up record](rc13_followup/README.md) tracks the matched RC13 challenger, the queued 400 packaged RC12 games and the completed held-out reply-model diagnostic. The three original K2 runs retain their workers and decision rules.

## 8. Second pass at ideas (about 18:25 host time), with three quick tests and a fresh read of the runs

### New evidence

- **The stricter king check (K2) is losing so far, and the games show why.** Against rc13 it stands at 44.8%
  [34.1, 55.5] after 67 games, against v10 at 46.9% after 32 (rc13 itself: 61.0%), against v9 at 65.6% after 16.
  In replay it halves walk-ins (5 of 23 unsafe against 11 of 23 for rc13), but in the games against rc13 its
  king takes a quarter more steps (583 against 471 in the same games), its walk-in rate is no lower (2.4% against
  1.9%), and it makes half the unseen king attacks (0.45 a game against 0.81). The rule penalises every move that
  carries king risk, including the risk that the king is *already* attacked on a few light boards; the bot then
  runs from attacks that are not there and loses the time it needs for its own. One game ended with 3 s left.
- **Material is worth at least what the search thinks.** Leader's score in the 1,128 field games against the
  value scale's prediction, at ply 60: lead 1-2 points 66% (scale: 61%), 3-4 points 80% (75%), 5-7 points 95%
  (87%). So the premise I wrote into the king-check plan, that material is overvalued against king risk, is not
  supported. (Stronger teams are more often the leader, which inflates these a little.)
- **Rank is decided from level positions after move 30.** Score from the position at ply 60, by material:

  | | 3+ ahead | level | 3+ behind |
  | --- | --- | --- | --- |
  | Greek Gift | 98% (21 games) | 80% (79) | 58% (12) |
  | Knight Vision | 94% (34) | 69% (43) | 11% (9) |
  | Farsight | 88% (28) | 67% (61) | 15% (10) |
  | duck, Foggy Fischer | 92%, 85% | 58%, 58% | 0%, 25% |
  | Fogitos v10 | 90% (20) | 52% (58) | 18% (17) |

  Everyone converts a lead about equally. The top three win the level games, and Greek Gift also wins most of
  the games it is losing on material.
- **Greek Gift keeps the fewest blind lines into its king** (1.22 of 8 a turn, no blind line on 49% of turns;
  we have 1.43 and 43%), but Knight Vision and Farsight have more than we do, so shelter by sight is Greek
  Gift's habit, not a general mark of the top.

### More ideas

22. **Penalise only the risk a move creates (replaces K2).** Take as baseline the risk of leaving the king where
    it is (the smallest risk among moves that neither move the king nor open a line to it) and apply the stricter
    reading only to the excess of a king step or line-opening move over that baseline. Walk-ins are exactly such
    excess; phantom attacks are not. All 18 kings we lost to the top ten were moves with at least 2% risk under
    the engine-informed belief, and only 7.6% of our moves were, so a floor on self-made risk has room to work
    without touching most play. Test first on the walk-in set and on the games K2 just lost.
23. **Let the search expect typical mistakes, not best replies.** At the opponent's turn in the tree, mix the
    solved reply with the move model's reply (say 30 to 50%). This is the general form of idea 1: the search then
    values positions by how real bots answer them, which covers unanswered attacks, walk-ins and loose pieces at
    once. Larger change to `search.hpp`; the model-based credit of idea 1 is the cheap first step towards it.
24. **Aim at the level middlegame.** Spend the clock where games are decided: a smaller share before move 20
    and a larger one from move 25 to 60 (today the budget is flat). Phase the attack credit the same way. Read
    scores "from level at ply 60" in our own test games as a sharper indicator beside the win rate.
25. **Solve small beliefs exactly.** The deep check lost points because it trusted the 32 heaviest boards of a
    large belief. From move 50 the median belief is about 240 boards and often a few dozen: run the deep check
    only when it can cover every board (a gate on belief size, the code exists in fast47 to fast49). That is the
    phase idea 24 says matters, and the place where the king-against-king walk-in happened.
26. **A mode for losing positions.** From three or more points behind Greek Gift scores 58%, we 18%, most teams
    near zero. When behind: more credit for unseen attacks, keep pieces hidden and on the board, refuse even
    trades. When ahead nothing needs changing (90% converted).
27. **Fit the missing terms of the evaluation from true boards.** With the engine's value as a fixed offset, fit
    on the 9,776 saved games what the outcome also depends on: our unseen men bearing on their king's zone and
    theirs on ours, blind lines into each king, an unseen rook on the seventh rank. Offline; it tells us which of
    ideas 1, 8 and 24 carry weight before any is built, and gives their sizes instead of a guessed 0.3.
28. **Screen at a fast time control.** Every answer today cost 200 games of nine minutes. Knight Vision plays
    at 0.3 s a move and is ranked third, so much of what matters is not depth. Check once whether a known effect
    (attack credit against v10, +8) shows at a quarter of the clock; if it does, screen evaluation-type changes
    four times faster and confirm only the winners at full time.
29. **Think on the opponent's time**, if the arena's rules allow it. Most teams take 3 to 5 s a move and our
    worker waits. Continuing the search on the boards that survive our own move would add half as much search
    again at no clock cost. Needs a check of the rules and of whether the two bots share processor cores, since
    there it would slow the opponent.
30. **Tell opponents apart by speed.** We can time each reply ourselves. A bot answering in 0.3 s is a different
    kind of opponent from one taking 5 s; with idea 11 (how closely they follow the engine) that gives a few
    opponent types and settings for each, without needing to know the team.
31. **Learn the kills.** From Greek Gift's, Knight Vision's and Farsight's won games: which piece takes the king,
    from how far, set up how many moves earlier, and against which king positions. Two of our losses were to a
    rook waiting unseen on our second rank. Patterns that recur become terms in idea 27 or checks in idea 22.
32. **Nothing to win, nothing to risk.** With no way left to win on the board (king against king cost us one
    arena game), play only moves with zero risk on every board.
33. **Capture with the cheapest man when the belief is unsure.** In one replayed loss the queen took a knight
    that a knight could have taken; where two men can capture and recapture is possible on more than a few boards,
    prefer the cheaper one unless the search's margin is large.

### What changes in the plan

- Step 1 of section 6 stands, but expect K2 to fail its rule; if it does, the next king rule is idea 22, not K2.
- Before building anything for the attack side, run idea 27 offline: it prices ideas 1, 8, 24 and 31 from data.
- Try idea 28 early; if fast screening holds, everything after it is four times cheaper.
- Order after that: idea 22 and idea 1 in one worker revision, then idea 25 (gate only), then idea 24 (clock).

## 9. Running log from 18:28 host time

**18:28. The stricter king check (K2) fails; runs stopped early.** Against rc13: 41.1% [32.2, 50.5] after 90 games
(26-15-44 at the 85-game read; the registered bar was 55%). Against v10: 50.0% after 49 (rc13 itself 61.0%).
Against v9: 56.2% after 24. In the games against rc13 the K2 side stepped onto secretly attacked squares on
2.9% of its king steps and rc13 on 1.6%, so the rule did not even do its own job in live play, although on the
walk-in replay set it cut unsafe replies from 12 of 27 to 5 of 27. Its king took 791 steps where rc13's took 611.
Reading: charging for all king risk makes the king run from chances it did not create, into worse places. All
three runs were stopped early for this; they finish the games in flight and are archived at the next read.

**18:29. Walk-in replays, first arms, stopped at 66 cases** (`runs/walkin/report-first-arms.txt`): unsafe replies
v10 23 of 66 (35%), rc12 21 of 66 (32%), rc12 with board-count risk alone 25 of 66 (38%). Engine values alone
barely move this set (11 fixed, 9 broken against v10), and board-count risk alone does nothing. rc13 continues
as the reference for the new arms.

**18:30. Worker fast55 and research package `release/v11-rc14`** (rc13's settings; new code off unless set).
`FOW_KING_SELF=s` charges s per unit only for the chance of losing the king that a move adds over leaving the
king where it is (the median chance among moves of other men), and lets the king check replace a move that adds
at least the gap when a safer move then reads better. This is idea 22. Now replaying the walk-in set with
`FOW_KING_COUNT=1` and `FOW_KING_SELF` 1 and 3 (`runs/walkin/s1`, `s3`), beside `runs/walkin/rc13`.

**18:29. Packaged rc12 started** against v10 (200 games), v9 (100) and v8 (100): `runs/rc12-{v10,v9,v8}`, plans
`release/plan_rc12_*.json`, seeds 2752000001+, 2754000001+, 2756000001+. Why: against v9 and v8, rc13 catches
fewer attacked kings than rc2 did (0.20 and 0.28 a game against 0.275 and 0.375) although it makes about as many
unseen attacks; rc12 tells whether that comes from the engine values or from the attack credit.

**18:32. We spend the clock in the wrong place.** Seconds a move by the mover's move number, field games:

| | 1-10 | 11-20 | 21-30 | 31-45 | 46-60 | left at the end (median) |
| --- | --- | --- | --- | --- | --- | --- |
| Greek Gift | 5.7 | 7.3 | 5.9 | 4.1 | 2.4 | 15 s |
| Team 319 | 3.8 | 6.9 | 6.6 | 5.5 | 2.8 | 12 s |
| Next | 3.6 | 8.3 | 5.8 | 3.7 | 2.4 | 35 s |
| Farsight | 4.0 | 6.0 | 4.7 | 3.7 | 2.9 | 68 s |
| Knight Vision | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 | 247 s |
| Fogitos v10 | 6.9 | 4.9 | 3.6 | 2.7 | 2.3 | 72 s |

We think longest in the first ten moves, when almost nothing is unknown, and are down to 2.7 s by moves 31-45,
the stretch that decides games (section 8); we also leave 72 s unused. Test registered and queued behind the
rc12 runs: arm T2 on rc13 against rc13 (`runs/clock-phase-h2h`, `release/plan_clock_phase_h2h.json`, seeds
2758000001+, 200 games): 3.5 s a move for ten moves, then 6 s until about move 26, then (clock - 30) / 12. Only
launcher settings change (`FOW_SEARCH_EARLY_TURNS=10`, `FOW_SEARCH_CAP_EARLY=3.5`, `FOW_SEARCH_CAP=6`,
`FOW_CLOCK_SHARE=12`). Bar: 55% with no forfeits and a lowest final clock above 20 s.

Next free seed block: 2760000001.

**18:40. How much clock we leave, and whether we can run it down (owner's question).** Arena, v10, 118 games
against top-20 teams: clock at the end mean 77 s, median 72 s, 5th percentile 60 s. No time forfeit in the 200
listed arena games of v9 and v10, and none in today's test games. Greek Gift ends with a median 15 s and never
went below 12 s in 138 games; Team 319 ends with 12 s and forfeited once in 128.
The catch is spikes. Our longest single move of a game is 8.3 s at the median, 16.2 s at the 95th percentile and
once 53.5 s; 13 of 6,042 moves took over 15 s and 3 over 25 s. One game dipped to 4 s even from today's reserve
of about 70 s. Greek Gift's longest move is about 9 s and its clock never surprises it. So settling at 10 s
would forfeit several games in a hundred until the long belief updates are bounded; settling near 35 s is
reachable now. Going from 77 s to 36 s buys about 0.8 s a move over a 49-move game, on top of what the stage
shift moves out of the opening (about 34 s).
The clock test was widened before any game was played (plan v2, 400 games, arms interleaved): T2 as above
(settles near 54 s) and T3, the same with `FOW_SEARCH_CAP=6.5` and `FOW_CLOCK_RESERVE=12` (settles near 36 s).
To go lower afterwards: cap a belief update at a share of the clock left (idea 34), then lower the reserve again.

**18:45. Clock work written up as a brief for another agent**: `benchmarks/arena_route/CLOCK_RESEARCH_PLAN.md`
(what is known, how the clock works today, the test already queued, seven steps from time accounting and a
clock simulator to bounding the long belief updates, finding the best shape, running the clock down and
thinking on the opponent's time; seeds 2780000001-2799999999 set aside for it).

**Private trap pricing follow-up, 18:40 Sketch5 time.** The [follow-up ledger](rc13_followup/README.md) records two held-out replay checks on estimating when an opponent overlooks a hidden tactic. The second model improved quiet-position log loss against v10, v9 and v8. An isolated matched test of the resulting leaf evaluator was dispatched in `runs/rc13-private-trap-price-20261129-v1` against all three frozen bots. The separate main-checkout geometric challenger continues against v10. The private duplicate RC12 dispatcher retired after one game started when the owner's RC12 runs appeared; use the owner's three ledgers for the 400-game field comparison.

**RC13 follow-up at 18:52 Sketch5 time.** The K2 processes ended after draining to 47.5/108 against RC13, 32/59 against v10 and 15/28 against v9, with zero forfeits; the 55% head-to-head criterion failed. A locally graded quiet-position leaf model improved over conventional features on novel openings but failed against v9. A player-private warning for threefold repetition was early in most flagged games and failed its own gate. Both results and the terminal K2 ledgers are preserved in the [follow-up ledger](rc13_followup/README.md).

**Clock follow-up, November 29.** The field archive contains 70 v10 games, 44 v9 and four v8. The 53.51-second move in the earlier clock brief was v8’s. On v10 the maximum was 8.71 s in 3,689 moves and the median final bank was 71.47 s. On 399 aligned A3 games, recorded search after setup averaged 6.59 s in moves 1–10 and 2.31 s in moves 31–45. On fixed held-out v10 trajectories the lowest simulated pre-increment bank was 19.9 s under T2 and 2.24 s under T3. That last game finished with 19.77 s, which illustrates why the minimum during play is worth recording alongside the registered final-clock test. The existing 400-game scheduler was still waiting for RC12-v9 and RC12-v8. See the [clock report, simulator and version census](rc13_followup/clock/README.md).

**19:18 Sketch5 time, November 29.** The quiet-trap evaluator passed Linux parity and short-clock safety (0/2 points, zero forfeits). Its 144-game matched screen opened with a v10 control draw. The separate hidden-exits screen stood at 4.5/8 against v10 and its parent at 4/7. The 20 paired king-correction continuations have verified prefixes and a live scheduler waiting for a lane. On the 200 archived A3-v10 games, even winning all ten games with the risky override would recover at most 8.5 points. A separate diagnostic verified ways to continue all 51 archived threefold draws against v10. A warning derived from repeated private views achieved only 15/126 precision on RC7 and failed qualification. The [follow-up ledger](rc13_followup/README.md) links the evidence, protocols and exact fork inputs.

**19:35 Sketch5 time, November 29.** The time-allocation replay test changed 21 of 28 flagged choices but missed its improvement criterion against a matched-cost control. The strict private repetition detector caught zero of 85 self-triggered draws across 815 games. Both results are final diagnostics. The defender reply forecast study is registered and its live scheduler is waiting for a lane. The existing 400-game T2/T3 scheduler is still waiting for the RC12 field jobs. The geometric hidden-exits change has 5.5/10 versus its parent’s 6.5/10 against v10. The quiet-trap change has 0/1 versus the parent’s 0.5/2. Both are partial live scores. [Clock report](rc13_followup/clock/README.md) · [Study results and protocols](rc13_followup/README.md)

**01:00 UTC, November 30.** RC12 finished at 59.5/100 against v9 and 80.5/100 against v8. It had 82.5/157 against v10 with 60 outright wins at this check. All three had zero forfeits. The 400-game RC13 clock comparison began on ten lanes. The archived A3 searches changed their preferred move late on 1,931 of 7,858 turns at moves 11–30, compared with 662 of 3,976 opening turns. Two additional diagnostics closed: always making a capture with a cheaper piece worsened the tactical grade more often than it improved it, and a ten-turn private opponent classifier reached 49.5% balanced accuracy on 149 novel-opening games. A gated RC14 field challenger is now registered on 32 new tactical decisions. Its first reader failed before games; the corrected controller passed the 120-case legal-menu audit and started with the original IDs. [Clock study](rc13_followup/clock/README.md) · [RC results and frozen inputs](rc13_followup/README.md)

**01:24 UTC, November 30.** Packaged RC12's final result against v10 was 108.5/200 (77W/63D/60L, zero forfeits). Its transfer results were 59.5/100 against v9 and 80.5/100 against v8. The old-worker A3 setting remains the stronger v10 lead at 122/200 points and 94 outright wins. In the live RC13 clock match T2 had 8.5/14 and T3 had 6/12 against stock-clock RC13, with zero forfeits. Both settings moved measurable expansion work into the middlegame. In separate stress replays, many consecutive modest belief updates projected a time loss even when no individual turn was exceptionally long. Adjusting the clock reserve or disabling optional engine weighting in isolation failed to protect every trajectory. The arena freezes both bots between their own turns. A held-out check of how much prior search survives the next observation uses the same 400 clock games. RC14's relative king-risk rule had completed 19/32 held-out cases. Two independent replay tests closed the blanket cycle-exit and hidden-recapture rules. [Clock tests and private receipts](rc13_followup/clock/README.md) · [Tactical studies and field ledgers](rc13_followup/README.md)

**01:40 UTC, November 30.** RC14's incremental king-risk rule repaired seven immediate king losses and introduced one on the 32 registered private replay decisions. This qualified it for the Linux preflight and field screen. A separate small-belief tactical candidate cleared the opportunity gate and the Linux parity and fork fixtures. Its 48 paired decisions are running on Sketch5. In the partial 400-game clock match, T2 had 14.5/24 and T3 had 8.5/23 versus stock-clock RC13, with zero forfeits. A separate equal-spend clock simulation found that changing a phase cap bought 0.81 s per move on moves 11–25 against v10 and only 0.01 s on moves 26–45. All three simulated schedules flagged on one archived stress trajectory. [Clock research](rc13_followup/clock/README.md) · [New candidates](rc13_followup/README.md)

**01:52 UTC, November 30.** Against v10, the private king scan knew of nonzero risk in all 41 searched terminal losses with an available immediate escape in the archived A3 panel. All but one of the 42 total escapable terminal losses had at least a minute in the bank. A separate prospective trigger passed its opportunity gate on RC7. The isolated workflow `runs/rc13-clock-risk-live-forks-20261130-v1` queues 80 fresh natural starts and paired terminal continuations against submitted v10 after the existing 20 override forks finish. [Full analysis and protocol](rc13_followup/clock/README.md#what-rc13-knew-when-it-lost-the-king)

**01:53 UTC, November 30.** The paired override study finished all 20 positions with no forfeits. Keeping the pre-override search move scored 1.5/10 versus 2/10 for the played move against v10; both branches scored zero on the five v9 and five v8 positions. The rule failed its points gate. The separate 80-start study passed its predecessor dependency and is waiting for a build lane. The RC14 safety preflight passed and its matched field screen is live. [Outcomes](rc13_followup/README.md)

**02:19 UTC, November 30.** The hidden-exits challenger finished at 12.5/24 against submitted v10 versus 14.5/24 for RC13 on the same seeds. Zero forfeits; no confirmation. The small-belief tactical verifier graded all 48 decisions. It changed 14 moves, with two materially better and four worse on the independent depth-ten check. The opponent reply model failed to improve Brier loss over native search on its 72 scheduled starts. In the live clock match T2 has 30/48 (21 wins) and T3 20/46 (13 wins) against stock-clock RC13. Zero failures on either side. The separate 80-start risk-fork study acquired its first lane and reached build/parity. In retrospective timing tests the T3 stress case needed 46.65 seconds of starting bank to survive 22 more moves with a five-second margin even with all further search refinement free, compared with the 32.46 actually available at the first crossing of 35. In an independent variation of the repetition study, the exact hidden-move replay assigned a median 0.7% probability to the 15 real RC7 endings flagged by the private round-trip pattern under a uniform opponent policy. [Clock probes](rc13_followup/clock/README.md) · [New findings and archived decisions](rc13_followup/README.md) · [Verified live ledgers](../../results/arena-route/rc13-complete-support-20261130-v1/closed-gates-and-live-clock-20261130-021929.json.gz)

**02:32 UTC, November 30.** The 400-game study reached 32.5/56 for T2 and 24/55 for T3 against stock-clock RC13. No forfeits or worker failures. RC14 and matched RC13 each won their first two games against submitted v10. The separate quiet-trap arm has 3/18 against v10 and its parent 8/18. RC13's prospective early king-risk study cleared both fork fixtures and finished its first natural start. We implemented an exact lookup for sliding-piece attacks. The Mac fixture passed 13,436,928 comparisons and both 100,000-board private histories. The separate Sketch5 benchmark is registered and waiting for a leased lane. Fixed-history analysis finds that protecting a five-second margin on the hardest RC12 path would require 24.8% less non-engine belief work for T2 or 52.4% for T3. [Clock report](rc13_followup/clock/README.md#an-exact-lookup-for-sliding-pieces) · [Live receipts](../../results/arena-route/rc13-clock-ray-lookup-20261130-v1/field-at-20261130T023230.json.gz)

**02:38 UTC, November 30.** In the twenty development openings shared by T2 and T3, all twenty lines diverged before swapping clock formulas would have changed the challenger's allowance. The unchanged opponent moved differently first in thirteen. The median first difference was ply 3. This motivates forking a genuinely common opening for the later-budget question. Natural-start scores were T2 34.5/59 and T3 26.5/59 against stock RC13, with zero forfeits. The first of the prospective risk study's served forks lost both ways. Two of 80 natural starts are closed. [Clock audit and per-prefix evidence](rc13_followup/clock/README.md#how-closely-matched-were-the-opening-moves)

**02:54 UTC, November 30.** T2 reached 41/71 points against stock RC13, T3 30/66, zero forfeits. Against archived v10, clock-dependent intermediate belief pruning occurred on 16 auditable decisions in four of 200 RC13-configuration games. Routine end-of-update pruning was much more common. The new opponent-memory predictor improved validation top-choice accuracy by 3.3 percentage points but failed qualification on novel openings. RC14 is 4W/1L against v10 in its partial screen, with four simultaneous lanes across the field. The private trap arm has 5.5/22 points versus v10 relative to its parent's 10/22, and cannot qualify. The live risk fork has four completed starts and one served intervention. The exact attack lookup is waiting for a leased lane. [Current ledgers](../../results/arena-route/rc13-clock-capacity-20261130-v1/live.json) · [Clock mechanism](rc13_followup/clock/README.md#does-a-lower-bank-also-prune-more-boards) · [Prediction audit](rc13_followup/move_memory/README.md)

**03:13 UTC, November 30.** The portable sliding-piece lookup passed its Linux fixed-work test, reducing complete serial belief time from 86.74 to 73.53 s (15.2%, paired 95% interval 0.5–24.3%). The same verified binary is queued in its own Sketch5 directory for production replay and conditional safety and field games. The live clock study has T2 at 45/82 points and T3 at 35/81 versus stock RC13. T3-033-White finished at 3.57 s, breaching the 10 s floor after 19 consecutive above-increment moves. The quiet-trap field screen finished below gate with 6.5 versus 10 points out of 24 against v10, 13.5 versus 16.5 against v9 and 19 versus 17.5 against v8. The alternative defender-history opportunity audit finished all 800 games and found qualifying missed attacks in only three of 103 A3 nonwins against v10. RC14's matched screen and the natural-start king-risk forks are still running. [Production test and clock evidence](rc13_followup/clock/README.md#sliding-piece-lookups-with-the-linux-production-worker) · [Field and opportunity results](rc13_followup/README.md#hidden-attacks-and-the-defenders-own-history)

**03:24 UTC, November 30.** Production weighting reduced the exact ray lookup's measured saving to 4.91% (95% paired interval 1.30–7.50%). It missed the preregistered 5% cutoff, with no attributable reduction in engine coverage and zero repairs. No matches launched. A separate affordability rule passed the T2 simulator gate on 589 archived trajectories, holding at least 33.85 s before increment and preserving 91.8–92.1% of normal refinement on moves 11–45 across the three A3 opponent panels. T3 preserved only about 83%, missing that gate. The T2-only native worker study has launched in a fresh directory with twelve private positions, two banks and both arms. It is a decision diagnostic. [Clock code and evidence](rc13_followup/clock/README.md#charging-refinement-to-the-increment-on-expensive-turns)

**03:31 UTC, November 30.** T2 lost opening 044 as Black when its native evaluator exited with 64.90 s remaining. The last successful turn had 619 compatible boards. The live log identifies an inherited castling evaluation bug also present in submitted v10, v9 and v8. A port of the earlier explicit-score repair passed all four real Stockfish mate and stalemate fixtures on both colors, three parser controls and default-off parity. The actual speculative board from the original forfeit was unavailable. This was the only recorded castling forfeit among 1,287 inspected first-completion research slots. The independent native T2 affordability diagnostic passed Linux compilation, default-off parity and its private clock-feedback fixture. [Castling repair and receipts](rc13_followup/castling_leaf/README.md) · [Current field scores and paired win intervals](../../results/arena-route/rc13-clock-affordable-worker-20261130-v1/strength-snapshot.json)

**03:39 UTC, November 30.** On the failed game's actual private transcript the repaired worker retained 682 boards at Black move 35. Twelve still allowed White queenside castling. The explicit no-PV leaf rule activated for the first time on precisely that turn. The research worker returned legal Qb4 (b8–b4). This was a reconstruction, with no change in the original forfeit or claim about the eventual game. A separate full-board audit found that only 3 of 42 immediately escapable final v10 losses in A3 and 1 of 52 in RC12 were forced over the following exchange. [Failure reproduction](rc13_followup/castling_leaf/README.md) · [Exact horizon witnesses](rc13_followup/terminal_escape/README.md)

**03:41 UTC, November 30.** The affordability rule finished all 48 native decisions. None of the twelve 15-second cases triggered a newly shortened subsecond budget, and only 13/24 arm pairs had identical board and root counts. No strength games. The 400-game clock comparison is still running with T2 at 56/102 versus stock RC13 (one diagnosed process forfeit) and T3 at 46/100 (zero forfeits, previously breached the 10 s final-bank floor). RC14 versus submitted v10 is 5/10 points, four wins, compared with 6/10 and five wins for matched RC13. The natural-start risk study has completed 18/80 starts with four served forks. [Field receipts](../../results/arena-route/rc13-clock-affordable-worker-20261130-v1/field-at-close.json) · [Native diagnostic](rc13_followup/clock/README.md#charging-refinement-to-the-increment-on-expensive-turns)

**04:23 UTC, November 30.** Giving the defender only its private sightings on the next exchange reduced guaranteed escapes from 39 to 14 terminal A3-v10 losses even with the true board supplied one enemy halfmove earlier. RC12-v10 fell from 51 to 20. The independent course referee reproduced disjoint reply sets even in a case with precisely one possible current board. The prospective safer-move trial has nine interventions in 34 starts, zero net saves and two net points lost (three worse, six tied). A separate 800-game audit found that pricing incoming hidden attacks symmetrically worsened terminal point prediction on every panel. Across 44,257 candidate decisions, two hidden attacks with incompatible defenses appeared on 77 RC13–v10 decisions but were missed in only one original nonwin under the registered definition. All three diagnostics missed their thresholds. T2 has 70.5/126 points against stock-clock RC13, T3 61.5/126. Direct timing transfer against v10 and v9 remains gated. [Private escapes and paired examples](rc13_followup/private_escape/README.md) · [Incoming attacks](rc13_followup/incoming_attack/README.md) · [Hidden move pairs](rc13_followup/hidden_choice/README.md)

**04:31 UTC, November 30.** T2 had 73.5/133 points against stock-clock RC13, including the known castling forfeit. Its complete-opening-pair 95% interval was 48.5–61.4%. T3 had 64/131 and a minimum final bank of 3.57 s. The repaired T2 transfer controller was alive and waiting for qualification before facing submitted v10 and v9. Pricing second visits passed its eight-game short-clock mechanism check with 20,533 priced leaves and started its field screen. A new private-history analysis one own turn before an ambiguous king loss served 3/25 v10 cases and 4/17 v9 cases. Its deliberately small shadow belief was inadequate for recommending an intervention. An independent timing audit put the total duplicated sampler charge below one millisecond over 400 archived A3 games. [Live score receipts](../../results/arena-route/rc13-earlier-defense-20261130-v1/live-field.json) · [Earlier defenses](rc13_followup/earlier_defense/README.md) · [Clock audit](rc13_followup/clock/README.md#does-the-sampler-consume-the-search-allowance-twice)

**04:46 UTC, November 30.** The recommended RC13 submission artifact is the qualified castling repair on the stock clock. Against the original stock-clock RC13, the moderate clock scored 76/140 points (paired 95% interval 47.9–60.7%) and the aggressive clock 68.5/141. The latter reached 3.57 s. The repaired field test against submitted v10/v9 is waiting for the original clock gate. A new fixed-work experiment is queued on one Sketch5 lane to reuse root values already computed by the opponent's solver traversal. Separately, using the average policy on legal disagreements removed four immediate king losses and introduced three versus v10, then removed two and introduced four versus v9. It failed the tactical gate. [Clock snapshot](../../results/arena-route/rc13-solver-pass-20261130-v1/clock-at-launch.json) · [Solver and decision audits](rc13_followup/solver_pass/README.md)

**05:00 UTC, November 30.** All twelve Linux solver trees agreed on fixed-work strategy fingerprints. Reusing expected root values saved 10.28% of solver CPU (95% paired interval 5.90–15.30%). The same binary is now running a flag-only field study against submitted v10 and v9. Four of its eight short-clock safety games had finished cleanly. A separate three-outcome model trained on 687 public games improved log loss from 0.9714 to 0.9600 on 125 held-out RC13–v10 games, with improvements against v9 and v8 too. It only predicts what happened to the move that was actually played. The new same-position comparison starts 60 games per opponent against v10 and v9 to measure what happens if RC13 acts on the recommendation. Both controllers were live. The moderate clock had 82/151 against stock-clock RC13, the aggressive clock 71/149. [Linux solver receipts](rc13_followup/solver_pass/README.md) · [Private model and test](rc13_followup/outcome_choice/README.md) · [Field ledgers and process receipts](../../results/arena-route/rc13-outcome-choice-forks-20261130-v1/launch-status.json)

**05:15 UTC, November 30.** Joshua requested keeping the opening allowance and spending more throughout the game. Stock and challenger run the identical castling-repaired RC13 binary. The higher allowance adds up to 0.5 seconds at any given bank. Four safety games started, and the live native processes showed both expected settings. The registered field screen covers submitted v10 and v9 with 24 games per clock and opponent. On fixed RC13–v10 histories, extra time averaged 0.43 s on moves 1–10 and 0.25 s on moves 11–20. One separate RC12 long-game stress trace flags in simulation. [Clock protocol](rc13_followup/clock/all_turn/protocol.json) · [Projections and live receipts](rc13_followup/clock/README.md#increasing-the-allowance-throughout-the-game)

**05:20 UTC, November 30.** The requested independent 400-game RC13–v9 confirmation is registered on Sketch5. It uses the released-candidate ZIP with the castling repair at its original clock against submitted v9-RC3, 200 new paired seeds reversed in color at 180+2. The first controller exited while printing its empty scoreboard before it launched any games. Its replacement passed three formatter fixtures, verified both ZIPs and passed an independent check reading one historical v9 game per color. At this check its live controller had 0 games in progress, 400 waiting and 0 completed. The historical 53.5/100 used RC13 settings on worker fast53 and remains a separate estimate. [Protocol](rc13_followup/v9_confirmation/protocol-v2.json) · [Sketch5 receipt](../../results/arena-route/rc13-v9-400-20261130-v2/launch.json)

**05:40 UTC, November 30.** The repaired stock-clock RC13 won both colors of the first seed pair against v9 in the new 400-game run. Three more games were playing. The all-turn half-second clock cleared eight safety games. RC14 S1 had 10/20 against v10 and could earn at most 14/24, below the registered 16/24. The prospective safer move had gained one, worsened six and tied 14 of 21 completed forks against v10, losing four points overall. In the previously captured 19-fork sample every change in outcome came while the estimated material balance was within two points. A historical value/risk consistency check found zero material-margin violations on 16,955 checked v10/v9 searches. A separate four-ply draw forecast reduced Brier loss on 123 held-out v10 games by 4.9947%; it narrowly missed its 5% admission criterion. The independent exact-second-visit field experiment is still running. [Verified field receipts](../../results/arena-route/rc13-value-risk-consistency-20261130-v1/latest-fields.json) · [First-risk and material audit](rc13_followup/clock/README.md#what-happens-when-rc13-accepts-the-first-risk) · [Draw forecast](rc13_followup/second_visit/README.md#can-four-moves-predict-a-draw-before-the-board-returns)

**06:12 UTC, November 30.** Frozen RC13 with the castling fix scored 9/15 against submitted v9-RC3 (8 wins, 2 draws, 5 losses). White scored 3.5/7 and Black 5.5/8. Three games were active, with 382 queued. The runner reported zero forfeits or worker errors. Both bots use their packaged clock settings at 180+2. [Match receipt](../../results/arena-route/rc13-v9-400-20261130-v2/live-0612.json)

An independent historical opening analysis learned one recommendation, White's fourth-move e4 after c4, Nf3 and cxd5 in one private observation history. In held-out A3 games against v10, e4 won both appearances and the usual dxc6 scored 7/11. No held-out opponent/build cell reached the predefined minimum of three appearances for each choice. The comparison is observational and the rule did not qualify for games. [Protocol](rc13_followup/opening_returns/protocol.json) · [Decision and counts](../../results/arena-route/rc13-opening-returns-20261130-v1/decision.json)

**06:36 UTC, November 30.** The independent 400-game match between frozen castling-repaired RC13 and submitted v9 reached 12/24 points (10 wins, four draws, ten losses). RC13 scored 5/12 with White and 7/12 with Black. Three games were running and 373 were queued. Both sides had zero forfeits and there were zero worker errors. [Verified match receipt](../../results/arena-route/rc13-v9-400-20261130-v2/live-0636.json)

The 80-start study of choosing a safer move at the first private king-risk warning finished five points behind ordinary play against v10. An independent historical audit found five qualifying nonwins in 191 v10 games where an enemy pawn promoted while RC13 was ahead, level, or down at most two material points. Only one promotion was recognizable in time from recent private pawn sightings. That result failed the promotion-study gate. [Fork results](rc13_followup/clock/README.md#what-happens-when-rc13-accepts-the-first-risk) · [Promotion audit](../../results/arena-route/rc13-promotion-20261130-v1/decision.json)

**06:52 UTC, November 30.** The 400-game stock-clock RC13 match with submitted v9 reached 18/31 points (16 wins, four draws, eleven losses). White scored 8/15, Black 10/16, with zero forfeits or worker errors. Four games were running. [Live match receipt](../../results/arena-route/rc13-v9-400-20261130-v2/live-0652.json)

The direct visibility calculation saved 43.9% of mask CPU on Linux. On all 24 private native searches the expansion-rate gain fell to 1.31% (paired 95% interval −1.30% to +4.61%) and the strategy update rate reached 99.49% of stock. It missed the registered 4% throughput threshold. The next independent diagnostic checks whether mixed evaluation depths in the reply-likelihood estimator distort how RC13 updates its belief. A 60-landmark Sketch5 controller has been registered and started. [Visibility result](rc13_followup/clock/bulk_visibility/README.md) · [Reply likelihood](rc13_followup/reply_likelihood/README.md)

**07:29 UTC, November 30.** The new overnight controller passed its Linux build, material fixtures for both colors and exact default-off parity. It began short-clock qualification on one leased lane. A 384-game 2×2 comparison crosses a material-dependent hidden-attack credit with the all-turn half-second allowance against submitted v10, v9 and v8. Its earlier clock-only comparison and the separate 400-game RC13–v9 match continue on their original seeds. The latter reached 38.5/63 (33 wins, 11 draws and 19 losses). [Overnight protocol and queue](rc13_followup/overnight_attack_clock/README.md)

The fixed-depth reply-likelihood test completed all 60 landmarks. Its effect on private-observation prediction was negative versus v10, positive versus v9/v8 and uncertain when pooled. It failed qualification for matches. [Sealed Linux observations and outcome](rc13_followup/reply_likelihood/README.md)

The independent two-turn forced-king study evaluated 3,517 material-ahead decisions across 782 uniquely verified A3/RC12 field games. It identified 45 games with an unplayed forced win. Every one of those games already ended in a win, including all seven such A3–v10 cases. No live experiment qualified. [Position census and independent referee witnesses](rc13_followup/forcing_setup/README.md)

**07:43 UTC, November 30.** The RC13 overnight experiment passed all 16 short-clock games without a forfeit or worker error. Both adaptive arms exercised increased and decreased credit. Both controls recorded zero changes. The 384-game comparison opened on five lanes. Stock RC13 separately scored 48/79 in the 400-game v9 match, with 41 wins, 14 draws and 24 losses. [Verified launch into full-clock games](../../results/arena-route/rc13-overnight-attack-clock-20261130-v1/strength-start.json)

The exact-second-visit field study stopped at its planned decision after 96 completed games. Against v10 both the priced and stock arms scored 13/24, with 10 and 11 outright wins respectively. Both scored 13.5/24 against v9. All 48 challenger games exercised the adjusted leaf value. [Paired outcome changes and replay archive](rc13_followup/second_visit/README.md#final-field-result)
