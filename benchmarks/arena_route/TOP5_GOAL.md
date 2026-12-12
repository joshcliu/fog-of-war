# Goal after rc9: the top five, checked on Sketch5

Adopted by the owner on 2026-12-06 (about 22:20 UTC): **"Yes, 65% lines off"**. It follows `V12_GOAL.md`, whose
four criteria `v12-rc9` met (live in the arena since 2026-12-06). An arena-rating goal was proposed first and
withdrawn by the owner the same evening: "this goal isn't tangible ... we need something that we can verify
locally". So the top five is the reason for the bar, and the bar itself is a number we can play out on Sketch5.

## What counts as reaching it

1. **65% against rc9 with the opening lines off on both sides.** A candidate, playing with
   `FOW_OPENING_LINES=0`, scores 65% or more against `release/v12-def` (rc9 with `FOW_OPENING_LINES=0` and
   nothing else changed; zip sha256 56a07053...) over 400 games: 200 colour-balanced pairs at 180+2 on Sketch5,
   fresh seeds, one plan registered before its first game, all 400 games played, no forfeit or worker failure.
   65% is about +108 Elo. The paired 95% interval is reported with it. A second run of the same build is a new
   registration and is pooled with the first, not picked from.
2. **No ground lost as it would be uploaded.** With its lines on, the same build is not below rc9 against
   packaged v11, v10, v9 and v8: both play the four on shared seeds (200 games each), and the paired difference
   candidate minus rc9, pooled over the four, does not lie wholly below zero. Criterion 4 of `V12_GOAL.md`
   carries over unchanged (under 10% kings lost within 16 plies to every test opponent that plays a known
   unseen-queen order: `v12-rc3`, `v12-gap` to `v12-gap4`), and `analysis/lines_exhaust.py` shows no scripted
   move that loses the king to an unseen man through six opponent moves.
3. **Replays of games against the top twelve.** On the positions of saved arena games against the top twelve in
   which our king was lost to a man we did not see (and the existing walk-in set of 120 and king-attack set of
   289), the build's unsafe replies are at most half of rc9's. **Baseline (2026-12-07): rc9 leaves its king
   capturable on 65 of the 117 top-twelve cases (55.6%), so a candidate may do so on at most 32**
   (`runs/top12-replay/rc9`, `src/walkin_report.py`; cases `runs/top12-replay/cases.jsonl.gz`, sha256
   46411794...). On the two older sets rc9 is unsafe on 41 of the 120 walk-in cases (`runs/walkin/rc9`) and
   on 76 of the 289 king-attack cases (`runs/replay2-v12-rc9`): a candidate at most 20 and 38.

A build that meets 1 and 2, with 3 measured, goes to the owner as the candidate (zip, `.sha256` and `.json` in
`fog-of-war-arena-route/dist/`, with its numbers). Uploading is the owner's; the arena then says whether the
calibration below held.

## Why 65%

Arena performance of our versions against their head-to-head scores on Sketch5:

| Step | Local score | Local Elo | Arena performance | Carried over |
| --- | --- | --- | --- | --- |
| v8 to v9 | 68% | +131 | 1810 to 1907, +97 | 0.74 |
| v8 to v11 | 77% | +210 | 1810 to 1940, +130 | 0.62 |
| v10 to v11 | 56% | +42 | 1891 to 1940, +49 | about 1 |
| v11 to rc9 (opening lines) | 76% | +200 | 1940 to about 1975, +35 | 0.2 |

Gains in the engine carried to the arena at about 0.6 of their local Elo; the opening lines at about 0.2,
because the arena's top half defends. Rank five stands at about 2047 and rc9 at about 1975 (38 games,
21:56 UTC on 2026-12-06): about +70 in the arena, about +110 locally from the engine alone, which is 65%. The
lines are switched off on both sides so that the bar measures the engine and nothing a defender takes away.
If rc9 settles nearer 1950, the same reasoning asks for about 71%; the bar stays at 65% unless the owner moves
it.

## How large it is, from our own record

- The truth-lift what-ifs of 2026-12-05 (v11's settings against v11): 46.5% with the belief as it is, 56.0% with
  the true board's weight times three, 61.8% times ten, 72.5% times a hundred, 73.2% with the board known at the
  roots. 65% lies at about twenty times the true board's present weight. No model we have built moved it by
  more than a few percent.
- The diagnosis of 2026-12-06 (`GREEK_GIFT_TALK.md`, 21:50 UTC): against the top eleven v11 has a blind check on
  offer as often as they do and plays it 9.9% of the time against their 21.5%; its king steps onto unseen
  attackers 0.52 times per 100 moves against 0.21. On the what-if arms the same counts rise with the lift to
  the top four's values. The gap to the top five is the belief; pushing the behaviour without the knowledge
  (attack credit, king caution) lost points earlier.

So the bar will not fall to tuning. It needs either the belief made much sharper where it matters, or a gain of
the same size from somewhere not yet found.

## Route

One change at a time, each kept only if it gains against `v12-def` on Sketch5 with the lines off.

1. **What is the enemy king's square alone worth?** `runs/v12-king-lift-v11` (plan
   `release/plan_v12_king_lift_v11.json`, 800 games, started 21:53 UTC on 2026-12-06). KK minus K1 at +10 points
   or more: go to 2. Under +5: the same question for the men that bear on our own king, then 3.
   **Answered 2026-12-07: told the square, 66.0% against 54.0%, +12.0 [+3.8, +20.0]; three and ten times the
   weight on it, -0.8 and +0.7.** About half of what the whole board is worth, all of it on the turns where
   the belief has lost the king (under a tenth of its weight on the true square in 16.5% of searches).
2. **A model of the king's square.** Fitted on arena replays, judged offline first: the belief's weight on the
   true square on held-out arena games (`move_policy/belief_check.cpp` with `CHECK_KING=1`,
   `analysis/king_share_report.py`), against the belief as it is. Into the belief only if it wins there.
   **Not built (2026-12-07):** the what-if's rule asked for +5 at three or ten times and got none, the belief
   is calibrated on the king's square (63.5% on held-out arena games), and a pooled static prior is worse
   there by 0.10 nats. A king model stays open only as a model of the opponent's unseen king moves.
3. Whatever the what-ifs point to next. Each candidate that reaches 58% or more in a 200-game screen against
   `v12-def` gets the registered 400.
   **Running since 00:45 UTC on 2026-12-07: `runs/v12-part-lift-v11`** (plan
   `release/plan_v12_part_lift_v11.json`, 1,200 games): the search is told exactly one part of the opponent's
   position (its queens; its knights, bishops, rooks and queens; its pawns; its men that bear on our king)
   against the whole board on the same seeds. A part worth +8 or more and half of the whole gets a model,
   the smaller object first; if none does, the value sits in the joint board and the part-model route closes.
   **Answered 03:34 UTC: the pieces (knights, bishops, rooks, queens) +31.0 [+22.5, +39.5], as much as the
   whole board (+28.3); the men bearing on our king +15.3 [+6.5, +24.2]; queens +11.0; pawns +8.0 with an
   interval touching zero.** The belief has 26.8% of its weight on the true placement of the pieces (king's
   square 56%, queens 71%, pawns 68%, threat set 72%).
4. **A model of the opponent's pieces, the men bearing on our king first** (the rule's smaller object).
   Offline before any game: `belief_check` extended to report the belief's share on each part on the
   held-out arena game sides; a model goes into the belief only if it raises the share there. Not started.
5. **The no-repeat rule** (worker fast72, `fast_eval/no_repeat_install.py`, package `release/v12-nr`): the
   first change to the bot since the goal was adopted, from the owner's question about draws. Screens running
   since 03:34 UTC: `runs/v12nr-vs-def` (600 games, arms OFF, NR2, NR1) and `runs/v12nr-vs-v9` (400 games,
   OFF, NR2). An arm that halves the draws and is +3 or more over OFF goes on to criterion 1's 400 games.
6. **A sparring opponent for defence** (`search_time/runner_spar.py`): `v12-def` told the true board, which
   attacks the king from the fog as the top four do (2.6 blind checks per 100 moves; our own builds give
   0.85). Every king-caution setting was judged only against builds that do not punish. Registered and
   running since 05:45 UTC on 2026-12-07: `runs/v12-spar-king` (plan `release/plan_v12_spar_king.json`, 1,000
   games; arms OFF, `FOW_KING_AVERSION` 1 and 3, the opening's strict check on every turn, priced choice on
   fresh roots). An arm at +8 or more over OFF goes on to a cost run against v9 and v8 and to the replays.

Checks to read beside every score, with the tools of 2026-12-06 (not criteria): blind checks on offer and
taken, blind checks given and king walk-ins per 100 moves (`analysis/arena_check_offers.py`,
`analysis/arena_king_hazard.py`, both read a study's `games/`).

## Status

- 2026-12-06: adopted. No candidate yet. Criterion 3's cases are fixed (`runs/top12-replay/cases.jsonl.gz`,
  117 cases from 39 lost games, built by `decision_bench/top12_cases.py`); rc9's mark on them is not measured
  yet. rc9 with its lines on against
  `v12-def`: 47.5% [42.2, 53.0] over 200 games (`results/arena-route/sketch5/v12rc9-lines-vs-def/`); rc9
  without lines against `v12-def`: 51.0% [45.8, 56.2], the same build on both sides, which is the zero of
  this goal.
- 2026-12-07 (00:46 UTC): no candidate yet. King what-if read (route 1 and 2 above). Criterion 3's baseline
  is in: rc9 unsafe on 65 of 117. The part what-if is playing; nothing has been tested against `v12-def`
  since the goal was adopted, because nothing found so far is a change to the bot.
- 2026-12-07 (03:45 UTC): part what-if read (route 3). Criterion 3's baseline complete (65 of 117, 41 of 120,
  76 of 289). First candidate change under test: the no-repeat rule (route 5). Still no candidate that has
  met any criterion.
- 2026-12-07 (06:00 UTC): **first candidate packaged, `release/v12-rc10`** (zip sha256 47627580...291f):
  rc9's settings plus the no-repeat rule (`FOW_NO_REPEAT=2`: +4.3 [-3.5, +12.0] against v9 with the draws
  cut from 45 to 18; +1.5 against `v12-def`) and without the White opening line (in the arena it won none of
  45 White games at once and rc9 scores 47% of 18 as White against ranks 13 to 25; locally it costs 7 points
  of White score against a defender). It is a small repair of rc9, **not a build that meets this goal**:
  criterion 1 is not met (52.0% against `v12-def` for the rule alone), and criterion 2 as written cannot be
  met by any build without the White line, because v11, v10, v9 and v8 are the only opponents that fall for
  it. Its confirmation against rc9 as packaged is registered (`release/plan_v12rc10_confirm_def.json`,
  sha256 7a52b700...5264, 400 games against `v12-def`, seeds 2906000001 on) and starts when the sparring
  study frees its lanes. rc9 in the arena after 89 games: performance 1895 [1830, 1965], rank 12, below
  v11's 1941; by the table above that asks for more than 65%, and the bar stays where the owner set it.
- 2026-12-07 (06:35 UTC): **two candidates packaged, neither meets this goal.** `release/v12-rc10` (above)
  and `release/v12-rc11` (rc10 with no scripted line at all; zip sha256 75bada3c...a022), both zip-checked
  and in `dist/`. Their confirmation is plan v2 (`release/plan_v12rc10_confirm_def.json`, sha256
  dffa11bd...8a52; arms R9, R10, R11 as packaged against `v12-def`, 600 games) and starts by itself when the
  sparring study of the king settings ends (about 07:57 UTC). Second candidate change built: a price on
  the material the reply can take at once (worker fast73, `release/v12-pa`); its sparring study
  (`release/plan_v12_spar_piece.json`, 800 games) and the turn bench (the positions our lost arena games
  turned on, `runs/turn-bench/`) start at the same moment. What the arena says the gap is
  (`GREEK_GIFT_TALK.md`, 06:30 UTC): we win 75% of the games we stand to win where Farsight and Greek Gift
  win about 90% (half of the shortfall is draws by repetition, the no-repeat rule's case), and we lose 14 of
  32 games decided before anyone stood to win where Farsight wins 38 of 47; Foggy Fischer's 108 points came
  from that second line alone. No change measured so far is worth more than a few points against
  `v12-def`; criterion 1 stays unmet.
- 2026-12-07 (09:40 UTC): **the owner set a goal beside this one: the next bot is to beat Greek Gift or come
  close to it, with Greek Gift's own methods** (`GREEK_GIFT_TALK.md` from 08:46 UTC). `v12-rc10` and
  `v12-rc11` wait for their confirmation (`runs/v12rc10-confirm-def`, about 11:25 UTC); the owner chose to
  wait for it before uploading either. What the morning found: Greek Gift does not outplay us early (0.83
  against 0.84 large errors per 100 moves through move 15) and wins on one late error of ours (7.6 against
  1.1 from move 31 to 45); our belief covers the true board as often as theirs by their own count (77.6%
  among the 128 heaviest); on the 74 positions our lost games turned on, the bot repeats a costly move on
  61% of replays, and where the belief is small (18 positions with 128 boards or fewer, true board searched
  in 17) it gives away 0.84 a move. So the next candidate change is depth where the belief is small: the
  deep check of fast47, gated on the size of the belief (worker fast78, `fast_eval/deep_gate_install.py`),
  on the bench first. Greek Gift's root recipe (priced choice, fresh roots half by weight and half even)
  is being read on the same positions. Mixing more of the even share into the move model is closed (no
  gain offline). Criterion 1 is still unmet by anything.
- 2026-12-07 (11:27 UTC): **confirmation read: rc10 +7.7 [-1.0, +16.5] and rc11 +5.5 [-3.8, +14.5] over rc9
  against `v12-def`, no failure, lowest final clock 50 s; by the plan's arena rule (rc9 as Black 19 points
  below v11's rates against ranks 1 to 25) rc11 is the one to upload.** Neither meets criterion 1. First
  change that moves the turn bench: the deep check on beliefs of 256 boards or fewer with a quarter of
  the weight spread evenly (worker fast80, `release/v12-de`): 0.53 to 0.27 on the 22 small-belief turning
  positions, control unchanged. It is in play against the sparring opponent (`runs/v12-spar-deep`) and
  against `v12-def` (`runs/v12-deep-def`, read beside criterion 1), 400 games each. The price on material
  at stake is closed (-1.0, -5.0, +0.3 against the sparring opponent). The opening's strict king check on
  every turn is the first setting to meet criterion 3 (30 unsafe of 117 against rc9's 65) and gained
  nothing in games.
- 2026-12-07 (13:50 UTC): **the deep check is rejected: +1.3 [-5.8, +8.5] against the sparring opponent
  and -16.0 [-24.0, -7.8] against `v12-def`** (35.8% against 51.8%; king walk-ins doubled). Its bench
  number had not held on a second replay either (0.38 where the first gave 0.27), and on beliefs over 256
  boards no rule over a deep check's table helps. What it leaves behind is about the measures, not the
  bot: a move's value to an engine that sees the whole board is not strength in the fog (the rule
  lowered it and lost 16 points), and an opponent that is told the board forgives play that ignores the
  fog, so no change is cleared on the sparring opponent alone any more. rc11 is still the build to upload
  (`dist/fogitos-v12-rc11.zip`); nothing found today improves on it. In play: the fog charge at the
  search's leaves (`FOW_LEAF_BLIND`, Greek Gift's fog correction for a shallow search) against both
  opponents (`runs/v12-spar-blind`, `runs/v12-blind-def`, 600 games each, about 16:10 and 17:20 UTC); on
  the turning positions its smallest dose changed nothing. Criterion 1 is unmet by anything.
- 2026-12-07 (17:10 UTC): **the strict king check on every turn is rejected in play: -12.5 [-20.2, -4.2]
  against `v12-def` (38.0% against rc11's 50.5%), -4.5 against the sparring opponent.** It is the only
  setting that meets criterion 3 on the replay set, and in whole games its king steps onto an unseen man
  more often than rc11's, not less. Criterion 3 as written (unsafe moves on the 117 positions where a king
  was lost) therefore cannot be met by a rule of this kind without failing criterion 1; a replay set of
  lost positions does not price a rule that acts on every turn. The milder `FOW_KING_AVERSION=3` is +4.5
  [-4.8, +13.8] against `v12-def` and +1.5 against the sparring opponent: second sample running
  (`runs/v12-king-def2`). Also read today: told the true board, the search still gives away 0.27 a move on
  the turning positions (0.49 as it is), so under half of that cost is knowledge. Built and in play:
  mirror boards, Greek Gift's last part (`release/v12-mr2`, `runs/v12-mirror-def`). rc11 is still the build
  to upload.
- 2026-12-07 (21:35 UTC): **king aversion is out: pool of 400 pairs -0.2 [-4.6, +4.1] against `v12-def`**
  (+4.5 and +3.8 over the first two samples of 100 pairs, -4.6 over the last 200). Mirror boards closed
  at -3.0 and -2.8; the leaf fog charge at -6.0 and -1.0; three times the thinking time changes nothing
  on the turning positions (and did not deepen the search: the solver made no more passes over a tree
  four times the size). No change found today improves on rc11; criterion 1 is unmet by anything and
  **rc11 is still the build to upload** (`dist/fogitos-v12-rc11.zip`). Next, on the owner's question of
  that evening (do some of our own components have to be undone before Greek Gift's parts pay?):
  `release/plan_v12_undo_def.json`, six arms against `v12-def` (their root recipe with and without our
  king check, opening check and no-repeat rule; with mirror boards; with their clock), 1,200 games.
- 2026-12-08 (09:55 UTC): **the undo screen is read: Greek Gift's root recipe with our three
  post-search layers off (arm GGU) scored 55.2% against `v12-def`, +10.2 [+1.8, +18.2] over rc11's
  settings on shared seeds** (`results/arena-route/sketch5/v12-undo-def/`, 1,200 games, no failure).
  Our layers off under our own recipe (U) +6.8 [-0.8, +14.2]; their recipe with the layers on +2.5;
  mirror boards and their clock add nothing. It is the first arm since the goal was adopted to
  qualify for a second sample, and it is not yet a result: rc11's arm was low in this screen (45.0%
  against 48.4% over its 1,400 games against this opponent), GGU is the best of five, and the host
  was loaded. Second sample in play on fresh seeds, 200 pairs an arm (R11, U, GGU;
  `release/plan_v12_undo_def2.json`, `runs/v12-undo-def2`, due about 14:00 UTC); GGU goes on only
  if the pool is +5 with a clear interval and the fresh sample alone is +3 or more, and then meets
  the sparring opponent before anything is packaged. Criterion 1 (65%) is unmet by anything; **rc11
  is still the build to upload** until that is settled.
- 2026-12-08 (13:30 UTC): **the undo result did not repeat.** On 200 fresh pairs GGU is +0.5 [-6.1,
  +7.0] over rc11's settings (pool of 300 pairs +3.8 [-1.2, +8.9]) and is closed by its registered
  rule; our layers off under our own recipe (U) is +3.2 [-2.2, +8.8] (pool +4.4 [-0.1, +8.8]) and
  does not go on (`results/arena-route/sketch5/v12-undo-def2/`). Taking our post-search layers off
  does not make Greek Gift's root recipe pay. Side result over 2,400 games against `v12-def`: the
  no-repeat rule costs two to three points against an equal opponent of our own family (it gained
  4.3 against v9); the king check and the opening check are worth about nothing there. Criterion 1
  is unmet by anything; **rc11 is still the build to upload.**
- 2026-12-08 (16:26 UTC): **nothing switchable moves the positions that lose our arena games.**
  The undo question is closed on the second yardstick too (sparring opponent: U -3.0, GGU -1.3 on 100
  pairs each). Our bot replayed in Greek Gift's own positions plays close to them by the full-sight
  engine (0.115 a move against their 0.098; their move half the time, our own replays agreeing 58%).
  On the turning positions of our lost arena games the cost is 0.48 with rc11's settings, 0.45 with
  our layers off, 0.49 with their recipe, 0.49 with three times the time, and 0.27 only when told
  the board. Greek Gift does not hide its men more than other teams and across whole games its moves
  show as much as ours; in the positions it reaches, our bot shows more than they did (one clear
  feature out of thirteen), which the worker's dormant hide term is now being read against on the
  bench (`runs/gg-seat/{H1,H3}`). In play: `runs/v12-final-def` (drawing the move from the solved
  strategy instead of its top move; 1,200 games, due about 19:45 UTC). Criterion 1 is unmet by
  anything; **rc11 is still the build to upload.** Arena at 15:36 UTC: Fogitos rank 10 at 1916 (rc9
  154-26-74 over 254, 65.7%), rank five 2039, Greek Gift 2210 on a new version 37.
- 2026-12-08 (17:40 UTC): **`v12-rc12` exists and is being confirmed; it is not a criterion-1
  build.** Reading the games of every study by what each side sees of the other, Greek Gift's root
  recipe (fresh, evenly drawn roots and the priced choice) moves our bot from a balance of sight of
  about -0.4 to about +2 (top arena teams: +1.1 to +3.0; Fogitos in the arena -1.4), in every study
  that had it, against both yardsticks. It scores the same as rc11 (+2.5 and +3.8 with intervals
  through zero; sparring -1.3). rc12 is rc11 plus that recipe as launcher defaults (host
  `release/v12-rc12.zip`, sha256 3b9f69ee...3271; zip check passed). Its confirmation from the zip's
  own files (`runs/v12rc12-confirm-def`, 800 games, due about 19:40 UTC) and a sparring leg decide
  whether it is offered beside rc11 as "equal locally, plays more like the top teams on one measured
  trait, not shown stronger". Criterion 1 stays unmet; rc11 remains the build to upload until the
  owner chooses.
- 2026-12-08 (21:00 UTC): **`v12-rc12` passed everything registered for it and is in `dist/` beside
  rc11; criterion 1 is not met by it.** From its zip: against `v12-def` 54.4% against rc11's settings
  at 54.2% (+0.1 [-5.5, +5.8]; +0.9 [-3.8, +5.7] over 300 pairs with the earlier sample); against the
  sparring opponent 33.8% against 28.0% (+5.8 [-2.5, +13.8]); no failure in 800 games of its
  settings, lowest final clock 19 s; zip check passed. It takes more kings from attacks left standing
  (21.5 against 16.2 per 100 games; Greek Gift's signature in the arena) and sees more of the
  opponent (+2.1 against +0.1), and it loses more material in exchanges (81.5 against 67.0). Equal
  locally, not shown stronger. `dist/fogitos-v12-rc12.zip`, sha256
  3b9f69eec7ac9eacb52b8e5388cb2a3c93c7201627179d09eb60b0c2b6a93271. The owner chooses between rc11
  and rc12; only the arena can say whether Greek Gift's two search parts pay against other teams.
  Arena at 17:59 UTC: Fogitos rank 10 at 1910 (rc9 161-26-78 over 265, 65.7%), rank five 2029, Greek
  Gift 2190.
- 2026-12-09 (10:52 UTC): **rc12 is not better than rc11 against the earlier builds; the
  recommendation between the two zips is now rc11.** rc12 minus rc11 as packaged: live v12 +0.8
  [-9.0, +10.5], v11 -8.5 [-17.0, +0.0], v10 -1.3 [-9.5, +7.2], v9 -3.5, v8 +0.5; pool of 400 pairs
  -2.6 [-7.1, +1.8]; as White 60.4% against 56.1%, as Black 45.2% against 54.8%
  (`results/arena-route/sketch5/v12rc12-field-*`). **No candidate meets criterion 1.** The hide term
  (`FOW_LEAF_HIDE=0.06`) scored +8.8 in its screen and +0.5 [-6.0, +6.8] on 200 fresh pairs: not
  packaged; it turned out to pick the opening (1.c4, 1...c5) and to lose short games as Black, while
  gaining past ply 60. Its forms that leave the opening alone are being screened
  (`runs/v12-hide-form-def`, worker fast84). From public replays the gap to Greek Gift has a number
  the arena shows within a few dozen games: against the top 20 Greek Gift is behind by 3 or more
  points at ply 80 in 5% of games and scores 68% from level at ply 60; rc9 28% and 52% (21% against
  the top seven). Arena at 08:31 UTC: Fogitos rank 10 at 1911 (rc9 212-33-95 over 340, 67.2%), rank
  five 2060, Greek Gift 2189.
- 2026-12-09 (14:03 UTC): **the hide term is closed in every form; there is no rc13.** Forms that
  keep rc11's opening, 150 pairs each against `v12-def`: on from our move 11 -0.8 [-7.5, +5.8];
  pieces and king only +1.3 [-4.7, +7.2]; the same at double dose -5.0 [-11.7, +1.5]
  (`results/arena-route/sketch5/v12-hide-form-def/`). The first form hid our men as designed (the
  opponent saw three points fewer of them from ply 20 on) and gained neither material nor points,
  so the balance of sight is not worth points against this opponent and the whole-game term's gain
  was its opening. Still no candidate meets criterion 1; the recommendation between the two zips
  in `dist/` stays rc11. In play: a screen of the one direction of the search budget never measured
  in whole games, more solver passes on a smaller tree (`FOW_SOLVE_TAIL` 0.3 and 0.5,
  `runs/v12-tail-def`, 900 games, ends about 15:45 UTC); the smoke showed two to three times the
  passes and no more settled a root strategy, so the prior is low.
- 2026-12-09 (15:50 UTC): **more solver passes on a smaller tree lose points; the search budget is
  closed as a lever in both directions.** A solve-only last 30% and 50% of each search: -3.5
  [-10.5, +3.5] and -9.3 [-16.0, -2.5] against rc11's settings over 150 pairs each
  (`results/arena-route/sketch5/v12-tail-def/`); passes two and four times as many, expansions
  down by a quarter and nearly a half, material and kings lost with them. Still no candidate meets
  criterion 1. In play: 200 fresh pairs of rc12 against rc11 on the board-told opponent
  (`runs/v12rc12-spar2`), the one yardstick on which Greek Gift's root recipe has read positive
  (+5.8 [-2.5, +13.8] on 100 pairs); it decides which zip is put to the owner. Arena at 14:37 UTC:
  Fogitos rank 8 at 1947 (rc9 229-35-100 over 364, 67.7%), rank five 2062, Greek Gift 2190.
- 2026-12-09 (17:24 UTC): **rc12 is now the zip recommended for the Greek Gift goal.** On 200 fresh
  pairs against the board-told opponent RC12 30.5% against R11 25.5%, +5.0 [-1.0, +11.0]; pooled
  with the first 100 pairs **+5.2 [+0.5, +10.1]** (`results/arena-route/sketch5/v12rc12-spar2/`),
  which meets the rule registered before the run. The gain is in level and short games through
  king attacks, not in material, and it is not the board-told opponent's king-check artefact.
  Beside it stands rc12's record elsewhere: +0.2 against `v12-def` fog-bound, -2.6 [-7.1, +1.8]
  against the five earlier builds (v11 -8.5 [-17.0, +0.0]). Criterion 1 of this file (65% against
  `v12-def`, lines off) is still met by no candidate. `dist/fogitos-v12-rc12.zip`, sha256
  3b9f69eec7ac9eacb52b8e5388cb2a3c93c7201627179d09eb60b0c2b6a93271; rc11 stays beside it
  (`dist/fogitos-v12-rc11.zip`, sha256 75bada3c...a022) as the choice if the owner weighs the
  older builds more. Nothing uploaded; uploading is the owner's.
- 2026-12-09 (20:31 UTC): **the choice between rc11 and rc12 is level again.** A third sample of
  the recipe against the board-told opponent came in at +0.8 [-5.8, +7.7] (150 pairs); the three
  together give **+3.8 [-0.2, +7.8] over 450 pairs**, and by the rule written before that screen an
  interval that includes zero sends the choice back to the owner as level
  (`results/arena-route/sketch5/v12-recipe-parts-spar/`). The recipe's halves alone are both
  below zero (-4.7, -3.5) and a larger even share adds nothing (-0.5): no further split or share
  is played. No local yardstick separates the two zips at the 95% level: board-told opponent
  +3.8 [-0.2, +7.8], `v12-def` fog-bound +0.2, the five earlier builds -2.6 [-7.1, +1.8]. rc12 is
  the build that carries Greek Gift's root recipe; rc11 is rc9 without its scripted lines and
  with the no-repeat rule. Criterion 1 is met by no candidate. Both zips are in `dist/`
  unchanged; nothing uploaded.
- 2026-12-10 (02:38 UTC): **rc14 not offered; the late-game screen is flat.** rc14 (the live
  bot's lines plus Greek Gift's root recipe) came in at -1.5 [-8.3, +5.3] against the board-told
  opponent and +1.8 [-5.3, +9.0] against `v12-def`; its rule needed zero or above on the first,
  so it stays out of `dist/` (`results/arena-route/sketch5/v12rc14-spar/REPORT.md`). The arena
  re-read of 20:36 UTC on 2026-12-09 makes rc10 the build without the recipe to recommend if
  anything is uploaded (rc9 as Black against ranks 1 to 25 is 3.5 points below v11's rates on 74
  games; the rule that dropped the lines read 19.1 on 27). On the owner's question of
  2026-12-09 (belief exhaustion in long games; behaviour after ply 50): the belief is trimmed in
  most searches from ply 21 and the true board's weight falls from about a hundred times an even
  share to three, but playing for a wider view from our move 26 (-4.2 and -1.2) or the recipe
  from move 26 (-4.8) gains nothing against `v12-def` over 150 pairs each
  (`results/arena-route/sketch5/v12-late-def/REPORT.md`). Criterion 1 is met by no candidate.
  `dist/` unchanged; nothing uploaded.
