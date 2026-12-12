# Research plan: use the clock better

A brief for an agent taking over the clock question for the Fogitos Fog of War chess bot. It is written to be
read cold. Date: 2026-11-29. Time control in the arena and in all tests: 180 s plus 2 s a move.

## The question

**November 30 direction from Joshua.** Preserve opening search time and test spending more throughout the game. The new experiment compares the verified castling-repaired RC13 with its own half-second increase, each facing submitted v10 and v9. Its eight short-clock safety games precede 96 strength games. T2 and T3 retain their original protocols and answer the earlier question about moving time out of the opening. [All-turn clock protocol](rc13_followup/clock/all_turn/protocol.json)

Fogitos finishes its games with about 75 s of its 180 s unused and thinks longest when it matters least. How
much strength is there in spending that time, and in spending it at the right stage of the game, without ever
losing on time?

Done means: a clock policy (launcher settings, plus a small code change if needed) that beats the same build
with today's clock by a clear margin, with no time forfeit in at least 400 games, and that holds against the
three older releases.

**Version audit, November 29.** The 118 Fogitos games behind the original field figures below include 70 v10, 44 v9 and four v8 games. The v10-only median final bank was 71.47 s. The longest observed v10 move was 8.71 s. The 53.51 s move belonged to v8. The public clocks alone cannot assign a long turn to belief updating. The [verified timing breakdown and clock simulations](rc13_followup/clock/README.md) use separately versioned public samples and 22,059 private RC13-configuration turns. The original protocol and seed allocations below remain the record of how the schedules were chosen.

## What is known

All numbers are from the 1,128 public arena games the top-20 teams played against each other at their live
versions (saved, packed, in `results/arena-route/arena-2026-11-29/field/field-games.jsonl.gz`; each game has
per-move clocks), unless a test run is named.

**Time remaining.** Across 118 Fogitos v8–v10 games, the final bank had mean 77 s, median 72 s and 5th percentile
60 s. No time forfeit in 200 listed arena games of v9 and v10, none in several thousand test games.

**Time spent by stage.** The table shows seconds per move by the mover’s own move number.

| | 1-10 | 11-20 | 21-30 | 31-45 | 46-60 | left at the end (median) |
| --- | --- | --- | --- | --- | --- | --- |
| Greek Gift (rank 1) | 5.7 | 7.3 | 5.9 | 4.1 | 2.4 | 15 s |
| Team 319 (6) | 3.8 | 6.9 | 6.6 | 5.5 | 2.8 | 12 s |
| Next (9) | 3.6 | 8.3 | 5.8 | 3.7 | 2.4 | 35 s |
| Farsight (2) | 4.0 | 6.0 | 4.7 | 3.7 | 2.9 | 68 s |
| Knight Vision (3) | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 | 247 s |
| Fogitos v8–v10 (pooled) | 6.9 | 4.9 | 3.6 | 2.7 | 2.3 | 72 s |

**The stretch we rush is the one that decides games.** Every team converts a lead of three points at ply 60
about 90% of the time. From level material at ply 60 Greek Gift scores 80%, Knight Vision 69%, Farsight 67%,
Fogitos 52%.

**Why we cannot simply run the clock down: spikes.** Our longest single move of a game is 8.3 s at the median,
16.2 s at the 95th percentile, and once 53.5 s. 13 of 6,042 moves took over 15 s, 3 over 25 s. One game dipped
to 4 s. These figures pool releases. All 13 moves over 15 s belonged to v8 or v9. Determining which
component caused a stall requires the private timing trace. Greek Gift's longest move is about
9 s and its clock never went below 12 s in 138 games. Team 319 runs equally tight and forfeited once in 128.

**Time is not everything.** Knight Vision is ranked third at 0.3 s a move. Earlier work on this bot found that
longer searches win games against our own older versions but do not improve its choices on a benchmark of
single decisions, so the size of the gain is an open question, not a given.

**One earlier data point.** Spending faster with the same shape (reserve 20, share 14) showed +4.1 points
[-2.1, +10.5] as one factor of an 800-game screen against v10.

## How the clock works today

Per move the search gets `min(cap, (bank - FOW_CLOCK_RESERVE) / FOW_CLOCK_SHARE)` seconds, never below 1 s,
where `bank` is the clock left after the belief update and set-up time counts against the limit
(`FOW_BUDGET_FROM_START=1`). The cap is `FOW_SEARCH_CAP`, or `FOW_SEARCH_CAP_EARLY` for own moves up to
`FOW_SEARCH_EARLY_TURNS`, or `FOW_SEARCH_CAP_MID` up to `FOW_SEARCH_MID_TURNS`. Shipped values: cap 8, reserve
30, share 20, no early or mid cap. So the first move gets 7.5 s and the limit decays as the clock does, towards
the level where `(bank - 30) / 20` equals the 2 s increment, which is 70 s. That is the 72 s we see.

Two more settings touch time: `FOW_BELIEF_RATE=14000` (boards kept before sampling, per second of clock left)
and `FOW_ENGINE_SECONDS=0.8` (cap on engine work inside a belief update, new in v11-rc12). All of these are
launcher defaults read from the environment, so a clock policy can be tested as environment variables on an
existing package with no rebuild. The code is generated by `benchmarks/arena_route/fast_eval/prepare.py`
(search for `clock_reserve`); its header documents every setting.

## Already running: do not repeat

**Live update, 01:00 UTC November 30.** Both prerequisite RC12 transfer matches finished. Sketch5 started the registered T2/T3 head-to-head at 00:59 UTC on ten four-thread lanes. The first ten games were playing, with zero finished and zero reported infrastructure failures. Across the independent stock-clock replay audit, the preferred move changed late in 16.6% of opening searches and 24.6% of searches on moves 11–30. See the [measured search work and definition](rc13_followup/clock/README.md#what-rc13-does-with-the-seconds-it-already-spends).

`runs/clock-phase-h2h` on the compute host (plan `release/plan_clock_phase_h2h.json`, 400 games, seeds
2758000001+) compares v11-rc13 with a new clock against stock v11-rc13. In the first nine games per setting, T2 scored 6 and T3 scored 5.5 points. Both bought more expansions on moves 11–20. A separate RC12 stress replay projected one T2 flag and two T3 flags in 190 games. In the toughest case 29 consecutive above-increment turns drained the reserve. [Live search measurements and clock stress cases](rc13_followup/clock/README.md#live-match-measurements)

- Arm T2: 3.5 s a move for ten moves, then cap 6, share 12, reserve 30. Should settle near 54 s.
- Arm T3: the same with cap 6.5 and reserve 12. Should settle near 36 s.

Bar: 55% or more with no time forfeit and a lowest final clock above 10 s. Read it with
`src/study_score.py runs/clock-phase-h2h` before planning anything below; it is the first data point for
steps 3 and 4.

## Work, in order

**1. Account for the time inside a move (no games needed).** Every test game records, per own move, where the
time went: `runs/<study>/metrics/<arm>-<pair>-<colour>.candidate.jsonl`, one JSON line a move, with
`beliefSeconds`, `constructionSeconds`, `searchSeconds`, `engineSeconds`, `kingCheckSeconds` and the board
counts. `runs/attack-confirm-v10` (272 games of the current build against v10) is a good source. Report by stage of the
game: seconds in belief update, search set-up and search proper; the distribution of the belief update's cost
and what predicts a spike (number of boards before and after, clock left). This tells how much of the 180 s is
search at all and how much of a tighter clock is reachable.

**2. Build a clock simulator (no games needed).** With the per-move costs from step 1 and the game lengths from
the field games (median 49 own moves, 95th percentile 84, longest 108), replay any schedule (early cap, cap,
reserve, share) through thousands of recorded games: seconds a move by stage, clock at the end, lowest point,
share of games that would have forfeited. Check it against reality first: today's settings must give about
72 s at the end, and T2 and T3 must match what `runs/clock-phase-h2h` shows. Then use it to choose schedules
instead of guessing; a game test costs hours, a simulation seconds.

**3. Bound the spikes.** Nothing below 35 s is safe until one move can no longer take 50 s. Find from step 1
what the long updates have in common. Candidate fixes, least invasive first: a steeper `FOW_BELIEF_RATE` when
the clock is low; a hard limit on a belief update as a share of the clock left (stop adding boards, keep the
heaviest); skipping the engine pass in the update when the clock is short. Test on replays of the recorded long
moves that the cap holds and that the true board is still tracked about as often (the belief-check tools in
`benchmarks/arena_route/move_policy/` measure that offline). A code change means a new worker revision; see
"Working rules".

**4. Find the shape.** The open question is not only how much time but where. With the simulator pick three
schedules that spend the same total and differ in stage: weight on moves 11-25, on 26-45, and flat. Test each
against the same build with today's clock (see "How to test"). If the results differ by stage, that is a
finding about the bot, not only about the clock: it says where the search is weakest.

**5. Run it down.** Once step 3 holds, lower the settling level in steps (36 s, 25 s, 15 s), each a simulator
pass and then a game test, stopping at the first level with a forfeit or a lowest clock under 5 s.

**6. Thinking on the opponent's time.** Most teams take 3 to 5 s a move and our worker waits. Before any code:
read the arena's rules and find out whether both bots share processor cores there, because on shared cores this
would slow the opponent, and that needs the owner's decision. If it is clean, measure how much of the next
search could be done ahead (the boards that survive our own move are known) and what it would add.

**Resolved from the course starter.** The arena pauses the entire submitted process, including its threads and children, between turns. Both bots share the cores. Preparation for a future turn costs time on our own clock. The retained-path analysis measures how much opening preparation survives the actual reply. [Course starter](../../vendor/mit-starter/README.md#stdin--stdout-protocol)

**7. Confirm.** The best policy from steps 4 and 5 against v10-rc19, v9-rc3 and v8-rc2, 200 games each, beside
the same build with today's clock, and a last check that an arena-style zip passes `src/zip_check.py`.

## How to test

- **Design.** Candidate = a package with clock settings in the environment; opponent = the same package
  untouched. 50% means no effect, so no reference run is needed. 200 games resolve about 7 points either way;
  screen at 200 and confirm at 400. Earlier work here was misled several times by effects seen at under 100
  games.
- **Safety is part of the result.** Report for every arm: time forfeits, lowest and median final clock, and
  seconds a move by stage (`src/study_score.py` gives the first three). An arm with a forfeit is not adopted
  whatever it scores.
- **Which build.** `release/v11-rc13` is the current research base. Clock settings are independent of the
  other open questions, so results should carry to whichever build is chosen; say so in the report if a later
  check contradicts it.
- **Commands** (compute host, from `/mnt/md0/jcliu/fow-arena-route`, Python at
  `/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python`):
  `python -B src/runner.py run --plan PLAN.json --out OUT_DIR --lanes N --min-lanes M --busy-limit 0.88`, then
  `python -B src/study_score.py OUT_DIR`. A plan is a JSON file; copy `src/release/plan_clock_phase_h2h.json`
  and change the id, question, arms, seeds and stopping rule. A game takes about nine minutes on one lane.

## Working rules

- **Uploads to the arena are the owner's.** Never enter the team token or any credential.
- **Register before you run.** Save the plan with question, arms, sizes, stopping rule and decision rule before
  the first game. Record early stops and negative results.
- **Seeds.** Use 2780000001 to 2799999999 for this work; lower blocks are taken.
- **Write only into your own folders.** Read `/mnt/md0/jcliu/fow-arena-route/{release,src}` but put plans and
  results under a new folder of your own and pass absolute paths to `--plan` and `--out`. Do not rebuild or
  edit anything under `release/` or `v7-fast*`. List a folder before writing into it; a script of mine
  overwrote a file today through a leftover link.
- **The host is shared**, with other users and with another session of this project that is using about 50
  lanes until late on 2026-11-29. Check the load first, start runners with `--min-lanes`, and never kill a
  process by a name pattern: look up the process id in one command and act on it in the next.
- **Runners do not grow** after they start, and a restarted runner replays games that an earlier, stopping
  runner is still finishing; `study_score.py` counts such a game once.
- **A code change** (step 3, step 6) should be a small patch against `fast_eval/prepare.py` proposed to the
  owner or to the session that maintains it, not a separate fork of the worker.

## What to hand back

A short report with: the time budget of a move by stage (step 1); the simulator and how well it matches the
recorded games (step 2); what causes the long moves and what bounds them (step 3); the tested schedules with
scores, intervals, forfeits and clocks (steps 4, 5, 7); the recommended launcher settings as a settings file
like `release/settings_v11_rc13.json`; and what was tried and did not work.

## Follow-up on equal-spend schedules

The phase-cap experiment in step 4 has an implementation constraint. In a fixed-history simulation calibrated at equal total spending, favoring moves 11–25 moved about 0.8 seconds per move into that window. Favoring moves 26–45 bought just 0.01 seconds per move because the bank-share formula was already binding. All three schedules projected one flag on the 190-game RC12 stress archive. The current T2/T3 strength match continues. [Methods, safety and validation results](rc13_followup/clock/README.md#can-a-later-search-cap-actually-buy-time-at-moves-2645)

On 41 of 42 escapable final losses in the saved A3–v10 replays, Fogitos still had at least a minute. The full-belief scan identified some danger on every one of the 41 ordinary searches. The new experiment uses this private signal to select a decision, then plays two continuations to test what a safer competitive move buys. [Clock at the decisive move and fresh fork design](rc13_followup/clock/README.md#what-rc13-knew-when-it-lost-the-king)

The fixed-history stress audit identified a limit on a search-only emergency cutoff. In the longest sustained overload examined in detail, T3 had 32.46 seconds when it crossed 35. Even zero further refinement required 46.65 seconds to maintain the five-second margin. Earlier intervention or less expensive belief updates would be necessary on that path. In the first ten development seed pairs, shortening the opening produced a similar frequency of carrying at least one line the opponent could not distinguish. The reserved 90-pair validation and the strength match are still pending. [Clock liabilities and opening carry measurements](rc13_followup/clock/README.md#how-early-a-low-clock-rescue-must-act)

The first exact speed experiment for step 3 replaces RC13's square-by-square scan along a sliding piece's line with a precomputed bitboard lookup. The local correctness fixture agreed on 13,436,928 geometric comparisons and both private histories through eight moves, including positions with 100,000 boards. The preregistered Linux replay measures the time for complete weighted updates. On the most demanding recorded RC12 path, T2 would need a 24.8% reduction in non-engine belief time throughout the game to keep five seconds before every increment. T3 would need 52.4%. [Exact lookup protocol and measured clock thresholds](rc13_followup/clock/README.md#an-exact-lookup-for-sliding-pieces)

All 20 development openings in the T2/T3 comparison diverged before the challenger's clock formula prescribed different allowances. In 13 the unchanged opponent made the first different move. A common live opening fork would isolate what spending more after move ten buys against v10. The 400-game natural-start study continues to measure overall playing strength against RC13. [Matched opening audit](rc13_followup/clock/README.md#how-closely-matched-were-the-opening-moves)

A lower clock bank also lowers the temporary board capacity during belief enumeration. Across 200 archived RC13-configuration games against v10, that ceiling produced a detectable intermediate trim in four games. The ordinary final reduction to 100,000 worlds was far more frequent. In the first twenty T3 development games one challenger triggered intermediate pruning on six moves and drew by repetition. Its true-board retention is unknown. [Counter audit and clock interpretation](rc13_followup/clock/README.md#does-a-lower-bank-also-prune-more-boards)

Step 3 now has a measured exact optimization. On Sketch5 the sliding-piece lookup saved 15.2% of serial belief-update time across twelve private histories with identical board and weight fingerprints. The registered production follow-up checks how much survives three threads and Stockfish weighting before spending games against v10, v9 and v8. [Linux results and production test](rc13_followup/clock/README.md#sliding-piece-lookups-with-the-linux-production-worker)

T3 has now failed the live minimum-bank requirement in step 4. White finished opening pair 033 with 3.57 s and a draw. Nineteen consecutive moves cost more than the increment, with a maximum of 3.73 s. T2's lowest final bank after 82 games was 41.96 s. [Private trace and clock accounting](rc13_followup/clock/README.md#t3-breaches-the-live-final-bank-floor)

The production version of the exact lookup saved 4.91% (paired 95% interval 1.30–7.50%) with three workers and Stockfish. It missed the preregistered 5% threshold. A separate clock rule that pays for optional search after observing the current update cost passed the 589-game simulated safety and refinement gate under T2. The Linux worker test compares actual decision quality and charged time at two clock balances. [Worker protocol and simulation evidence](rc13_followup/clock/README.md#charging-refinement-to-the-increment-on-expensive-turns)

The later T2 forfeit in opening 044 was a worker exit at 64.90 s. Private stderr identified an empty castling evaluation. Keep this loss in the T2 standings and count it separately from time forfeits. [Root cause and test](rc13_followup/castling_leaf/README.md)

The T2 affordability diagnostic finished all 48 native decisions. At a 15-second bank the ordinary worker was already under one second in the selected positions and the proposed rule shortened none further. Only 13/24 comparisons matched on both board and root counts. The diagnostic missed its gate and closed without strength games. The target for a future test is a naturally reached sequence of expensive updates with both actions evaluated from identical carried search and current belief. [Full Linux decision results](rc13_followup/clock/README.md#charging-refinement-to-the-increment-on-expensive-turns)

A direct timing screen against frozen v10 and v9 is now registered. Both arms use the repaired RC13 ZIP, so a change in crash handling cannot explain a difference between clock arms. The controller waits for the original 400-game T2/T3 study and the archive's full Linux checker. It opens games only if T2 meets its original qualification. Two preflight receipts record a seed reservation collision and a misread relative worker path, both before any games. [Transfer plan and gates](rc13_followup/clock/t2_transfer/protocol-v3.json) · [Verified November 30 timing snapshot](../../results/arena-route/rc13-castling-package-20261130-v1/timing-at-review.json)
