# Independent clocks for belief updates and opening search

The 96-game Sketch5 study uses the submitted Fogitos v6 Linux worker as the opponent in every game. The four challengers share its board sampler, 256-root search, carried tree, reserve recovery and legal standby policy. Each plays the same twelve seeds, 1948612000–1948612011, as both colors at 180+2.

| Cell | Updating the compatible boards | Nominal search refinement |
| --- | --- | --- |
| Control | Submitted v6 timing | 1 second |
| Belief | Up to 4 seconds or 5% of bank, whichever is smaller | 1 second |
| Opening | Submitted v6 timing | 4 seconds on own turn 1, tapering to 1 on turn 21 |
| Both | Separate belief allowance | Opening taper |

The opening bonus shrinks linearly between 60 and 20 seconds on the clock and disappears below 20 seconds. Search construction precedes the refinement loop. The existing settling pass follows it. The normal clock reserve and affordability check still apply. These figures are refinement targets, so a complete move can take longer.

When the belief allowance expires, the supervisor publishes the incumbent's legal standby decision and pauses the native process. Its enumeration cursor, intermediate candidate set and sampling state stay in memory. On the next turn, the worker resumes, processes intervening observations and the moves actually played in sequence, and can search once it reaches the current position. A completed stale decision has no authority to play. The time allowance is shared across the entire backlog. Multiple consecutive standby moves are a possible cost. A completed empty belief still follows the submitted reserve-recovery logic. This is in-process suspension and lasts for the game process's lifetime.

The Linux qualification matched all eight frozen fixed-work decisions across both colors. An interrupted Black trace caught up on turn seven after the recorded move f8e7. Both paths yielded 918,500 boards with the same order-sensitive digest. Separate fixtures checked both time schedules at low and high bank and verified the referee keeps a bot's paused worker stopped between turns.

The Linux scheduler admitted 64 parallel lanes, each with two physical cores. The preregistered analysis scores every game including forfeits, reports each 24-game cell and estimates both main effects and their interaction within matched seeds. Selection requires at least 15/24, a gain over the control and zero forfeits in that cell. A qualifying cell requires a new independent confirmation before any release decision.

[Protocol](../benchmarks/plans/sketch5-v6-phase-clock-matrix-2026-11-20-v1.json) · [Linux qualification](../results/sketch5-v6-phase-clock-matrix-2026-11-20-v1/qualification.json) · [Source and binary hashes](../results/sketch5-v6-phase-clock-matrix-2026-11-20-v1/build.json)

## Results

All 96 games finished on Sketch5. Both sides had zero forfeits. No cell met the 15/24 threshold for confirmation.

| Cell | W–D–L | Points | Median seconds per move on own turns 1–10 | Games dropping below 20 seconds |
| --- | --- | ---: | ---: | ---: |
| Control | 8–2–14 | 9/24 | 1.45 | 5/24 |
| Belief | 8–2–14 | 9/24 | 1.46 | 0/24 |
| Opening | 9–2–13 | 10/24 | 4.32 | 2/24 |
| Both | 9–1–14 | 9.5/24 | 4.27 | 0/24 |

Averaged across settings of the other factor, the belief allowance changed score rate by −1.0 percentage point (seed-paired bootstrap 95% interval −24.0 to +20.8). The opening taper changed it by +3.1 points (−11.5 to +17.7). The interaction was −2.1 points (−31.3 to +29.2). The control uses the research rebuild of submitted v6 with both timing flags off. The opponent uses the archived submission binary. The control kept its assigned seed in both colors and the opponent kept the seed one million higher. Recounting the 24 replay results gives the control 6/12 as White and 3/12 as Black. Its estimated score rate is 37.5% with a seed-paired 95% interval of 18.75–58.33%. Fixed-work parity covered eight opening decisions, so a systematic timed-build difference remains possible. These estimates compare the same seeds and colors against the same opponent.

The two capped cells needed standby for unfinished belief work on 118 decisions across 23 games. In 21 of those games the player later caught up and searched again. Five games ended with the player's king capturable immediately after such a standby decision. The replays establish timing and visibility. They cannot establish the move a fully updated search would have chosen in that position.

In the combined cell, seed 1948612002 as White, Black's queen moved from h4 to g3 and attacked the white king on g1. The queen was hidden from White. On turn 23 the latest finished belief still described turn 15. White had 119.2 seconds and played f5f6 from standby. On the referee board g1h1 was the only move that survived the immediate attack. In the four games sharing this seed and color, control and belief-only won, while opening-only and both lost. Their positions diverged.

A follow-up worth testing is to search a small set of boards that have already reached the current private observation while the remaining enumeration catches up. The first compatible boards can be unrepresentative. Any such policy needs measurements of root diversity, the time to a current legal decision and actual game points.

[Factorial estimates and per-cell scores](../results/sketch5-v6-phase-clock-matrix-2026-11-20-v1/summary.json) · [Replay audit](../results/sketch5-v6-phase-clock-matrix-2026-11-20-v1/replay-audit.json) · [Example game](../results/sketch5-v6-phase-clock-matrix-2026-11-20-v1/match/both-1948612002-white/replay.json.gz)

## Replay of the two motivating openings

A local fixed-work diagnostic replayed the first 18 Fogitos decisions of each example using its arena observations, actual played moves and recorded clock. In ctdw1l4n, the four-second policy needed standby on turns 8–14, reached the current position and searched on turns 15–17, then recorded a completed empty belief on turn 18. In 80m5eff2, it searched all 18 times. The same seed was used for both reconstructions. This replay fixes subsequent actions to those played in the arena, so it measures the timing mechanism and cannot score what would have happened if standby had played differently.

[Local trace results](../results/local-v6-phase-clock-matrix-contract-2026-11-20-v1/illustrative-arena-prefixes.json) · [Arena clock reconstruction](../results/arena-v6-ctdw1l4n-80m5eff2-clock-comparison.json)

## Independent 50-game comparison

Each cell plays the archived v6 opponent 50 times at 180+2 on Sketch5, across 25 new starting seed pairs. Both seeds stay with their board colors as the challenger switches seats. The assignment of the higher seed to White alternates across pairs. Each version therefore receives the higher stream 25 times and the lower stream 25 times. The four cells reuse the same schedule. The analysis treats the 25 color pairs as independent units and reports this batch separately from the original 96 games.

The candidate and opponent are the exact Linux executables used in the first panel. The remote runner rechecked their hashes and eight fixed-work control decisions, then verified the interrupted updater's 918,500-board endpoint. It scheduled 200 games on 64 disjoint lanes. Each lane contains two physical cores and their four hardware threads.

[Registered protocol](../benchmarks/plans/sketch5-v6-phase-clock-50-2026-11-21-v1.json) · [Seat and RNG assignments](../results/sketch5-v6-phase-clock-50-2026-11-21-v1/fixtures.json)

### Results of the 200 fresh games

| Variant | W–D–L | Points vs frozen v6 | Paired gain vs control (95% interval, percentage points) | Games below 20 seconds |
| --- | --- | ---: | ---: | ---: |
| Control | 22–6–22 | 25/50 | Reference | 3 |
| Belief | 15–4–31 | 17/50 | −16 (−36 to +5) | 0 |
| Opening | 21–9–20 | 25.5/50 | +1 (−17 to +20) | 11 |
| Both | 22–3–25 | 23.5/50 | −3 (−18 to +12) | 0 |

Every referee result and seat assignment was independently recounted. Both sides completed all 200 games without forfeiting. Two opening-only games lack the final move's internal telemetry, but both replays contain the move and outcome. The control's score of 25/50 arose from the played games. Only 10 of the 25 two-game pairs contributed exactly one point.

Averaging over the settings of the other factor, the estimated effect on score rate was −10 percentage points for the belief cap (paired 95% interval −22 to +2) and +7 for longer opening refinement (−3 to +16.5). The interaction was +12 (−17 to +38). The individual comparisons and factorial intervals are exploratory. None of the three challengers cleared 30/50.

The main practical difference was how the clock was used. Capping belief updates kept all 100 capped games above 20 seconds. These bots had to play 237 standby moves while unfinished updates caught up. They resumed normal search later in 43 of the 48 games that needed this form of standby. Eight losses immediately followed such a move. The control also finished every game on time. Opening-only scored within half a point of the control while dropping below 20 seconds in 11 games to the control's three. Keep submitted v6 as the playing checkpoint.

[Full paired results](../results/sketch5-v6-phase-clock-50-2026-11-21-v1/summary.json) · [Independent replay recount](../results/sketch5-v6-phase-clock-50-2026-11-21-v1/replay-audit.json)

### Two-core belief update replay

In the 50 control games, the challenger reported belief time on 2,288 of 2,302 moves. Of those, 95 updates took at least four seconds and 65 took at least eight seconds. We selected four slow early decisions from four different control games, including two that crossed the four-million-board cap. We replayed the recorded moves and private observations twice per implementation on the same two physical cores per game, alternating which implementation went first. The prototype used a second thread to enumerate opponent replies and test observations. One thread retained responsibility for deduplication and overflow sampling.

| Case | Serial mean | Two-thread mean |
| --- | ---: | ---: |
| Black turn 12, before overflow | 4.29 s | 3.54 s |
| White turn 12, before overflow | 16.22 s | 11.04 s |
| White turn 13, at overflow | 26.43 s | 21.16 s |
| Black turn 14, at overflow | 54.40 s | 42.84 s |

The four mean times sum to 101.34 and 78.58 seconds respectively, a 22.5% reduction. All 147 replayed operations matched on generated counts and ordered active and reserve board digests. The last opponent move in the largest case generated 120,021,808 candidate children from 3,089,323 parent boards. Each implementation kept 262,144 active boards and 262,144 in reserve.

The timings include applying the previous own move and advancing to the next decision. They exclude move search and wrapper overhead. The four-second crossing is a property of the replay means. Full-game clock behavior, standby frequency and game points require separate measurement under the playing clock. A test of the two-thread implementation in v6 can hold the incumbent clock policy and sampling constant.

[Protocol and case selection](../benchmarks/plans/sketch5-v6-belief-parallel-probe-2026-11-21-v1.json) · [Timing and equivalence results](../results/sketch5-v6-belief-parallel-probe-2026-11-21-v1/summary.json)

### Proposed playing test for two belief-update threads

The playing question is whether faster completion of the *same* private belief improves clock use or score against submitted v6. The replay gain motivates this test. V6 caps ordinary refinement at about a second, so a faster update may mostly preserve bank. The opponent-history model is an independent change and belongs in a separate experiment.

**Implementation.** Build one Linux challenger from the frozen Deadline + Reserve sources. A proposed opt-in setting, `FOW_BELIEF_THREADS=2`, selects the replay prototype for ordinary opponent updates with at least 4,096 parents. One thread checks the first block of 2,048 parents while a helper checks the next. Only the coordinator writes the global deduplication set and the seeded overflow sample. Commit survivors in native order. Join the helper before search, on errors, and before publishing a new belief. Deadline-limited reserve replay and small updates use the existing serial path. Keep v6's normal clock, root target, hard deadline, reserve and Stockfish settings in both arms. Record worker CPU time, merge time, peak process-tree RSS and parent count without adding timing calls to the inner board loop.

**Qualification.** Freeze both executables, the build inputs, Stockfish, wrapper and fixture list before play. Re-run the four archived hard turns through the integrated worker, including both cap crossings. Require identical active and reserve board counts and order digests, generated counts and overflow counters at every completed update. Compare one-thread rebuilt play with the archived binary at fixed work on both colors. Exercise reserve restoration and interrupt the helper during an update. Check timely legal standby, cleanup of all threads at game end and absence of a partially published belief. Run four fresh short-clock games per arm (15+1, two color pairs, base seeds 2127515001–002). Any mismatch, illegal response, forfeit or isolation error stops qualification.

**Playing test.** Play 50 games with the two-thread challenger against archived submitted v6 and 50 with the one-thread build against that same archive. Use 25 fresh seed pairs starting at 2127515101, ending at 2127515125, and a second stream one million higher in each pair. Swap challenger colors, keep the streams with their colors in the return game, and alternate which color receives the higher stream across pairs. Interleave arms on matched two-physical-core Sketch5 lanes with both SMT siblings. Charge the full 180+2 clock and use the same memory and process-isolation checks as the [preceding 50-game comparison](../benchmarks/plans/sketch5-v6-phase-clock-50-2026-11-21-v1.json).

**Decision and interpretation.** Count terminal points and every forfeit. Report the two-thread score against the archive and the paired score difference from the rebuilt serial control, with a 95% interval resampling whole seed pairs. Record belief wall time by input size, the slowest updates, clock before decisions, standby causes and completed search work. Inspect the first two wins and losses with a belief update over four seconds, in fixture order, with each player's private observations. Full games diverge, so isolated speedup claims use matched replay inputs. A complete two-thread score of at least 30/50, positive paired gain over control, zero forfeits on either side and clean audits qualify for a fresh independent confirmation. An infrastructure failure preserves the evidence and stops the run for review. Faster clocks alone establish an engineering result.

### Results of the two-thread playing test

The Linux challenger reproduced the ordered active and reserve board digests at all 147 operations on the four archived histories. In a deliberate interruption, the wrapper played a legal standby move, resumed the worker and reached the expected 1,235,467 boards. All eight short-clock safety games passed. Both arms used the same rebuilt executable and played the same archived v6 opponent on the same 25 seed pairs at 180+2. [Execution protocol](../benchmarks/plans/sketch5-v6-belief-parallel-playing-2026-11-21-v1.json) · [Qualification](../results/sketch5-v6-belief-parallel-playing-2026-11-21-v1/qualification.json)

| Belief updater | W–D–L | Points | Updates over 4 s | Standby on deadline | Standby on empty belief | Forfeits by either side |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| One thread | 18–12–20 | 24/50 | 127 | 17 | 34 | 0 |
| Two threads | 19–7–24 | 22.5/50 | 125 | 26 | 18 | 0 |

The paired score difference was −3 percentage points, with a 95% interval from −21 to +14. Two threads missed the 30/50 threshold. The helper ran on 555 turns across 45 games. The recorded slow updates used 1.12 core-seconds per wall second in aggregate across both workers. The coordinator spent 28% of that wall time inserting the helper's results, excluding its own insertions. Median minimum bank was 173.5 seconds with the helper and 157.7 seconds without it. Games diverged before the first comparable large update on every shared opening prefix. The four fixed-input replays above support the speed estimate. Raw timing totals from different games depend on the positions reached.

All 100 normal-clock games and eight safety games passed an independent referee and clock replay. A single final serial move lacked internal telemetry. Of the parallel bot's 24 losses, its final move came from normal search in 17, deadline standby in five and empty-belief standby in two. In one deadline loss, White had 2.66 seconds left after an unseen promotion on e1. It played f2–f4 and left its king exposed, though two moves would have escaped on the actual board. In an empty-belief loss, Black had 160.6 seconds and zero compatible boards when it played Kf7–e8 into an unseen attack from e4. Conversely, parallel Black won another game after spending 21.22 seconds on an early update; the opponent eventually played a deadline standby move into a hidden attack. The losing examples distinguish a late usable move from an exhausted belief. They do not establish that provisional search would have selected an escape. [Match summary](../results/sketch5-v6-belief-parallel-playing-2026-11-21-v1/summary.json) · [Replay audit and selected positions](../results/sketch5-v6-belief-parallel-playing-2026-11-21-v1/replay-audit.json)

### A separate way to use two cores during a long turn

The enumerator above speeds up the time to a complete belief. There is another useful milestone, the time to the first searched move the wrapper could actually play. In the 200-game clock study, an unfinished update led to 237 standby moves. The following design would put a provisional searched move in that gap.

* The first worker owns the ordinary v6 belief, reserve, overflow seed and native insertion order. It consumes all private observations and the move actually played. The second worker gets a read-only snapshot of the preceding completed belief and the same private inputs. It visits distinct parents in a seeded random order, enumerates legal successors, filters them through every outstanding observation, and deduplicates the surviving boards. It can then call the move search on an immutable sample. This first version repeats a little enumeration to keep the authoritative update reproducible. Its sample can be biased, particularly when only a few parent families survive.
* While the two workers overlap, give each one physical core. The provisional search uses a private tree, single-threaded search and a single-threaded synchronous evaluator. Its published result includes the full private-history identifier, turn number, actual preceding move, number of sampled parents, number of distinct survivors and a legal completed policy. The wrapper prefers a completed ordinary policy for this turn, then a completed provisional policy for this turn, then existing standby. Neither the approximate belief nor provisional regrets enter the permanent pool or tree. If a standby or provisional move has already gone out, the next turn records that actual move, even if ordinary search later preferred something else.
* First replay paired slow turns under two physical cores with both schedules. Record time to first searched move and complete belief, how often the provisional move is ready before standby, and whether early boards miss a king threat present in the completed belief. Check private-only inputs, zero stale publications and unchanged completed belief and reserve digests. Include fast turns to measure overhead and cases where no sampled parent survives. A later fork comparison can branch from the same two private histories, carried trees and clocks at the first decision where the two schedules play different moves. Count subsequent clock cost, recoveries, forfeits and terminal points. The proportion of all games reaching such a fork must accompany the conditional result.

### What the provisional search actually did

We replayed all seven distinct deadline episodes from the 100-game comparison above. A second physical core sampled up to 1,024 parents at the last completed turn and searched up to 32 surviving boards with 0.35 seconds of refinement. Only the actor’s successive observations and actual moves entered the helper. It carried its sampled belief through the episode. We checked each suggested move and root against an independent referee after the decision. The first remote launch failed during Stockfish initialization on every lane. The amended launcher initialized engines one at a time under the same process-local memory setting as the matches. Both attempts are archived. [Initial protocol](../benchmarks/plans/sketch5-v6-provisional-search-replays-2026-11-21-v1.json) · [Execution amendment](../benchmarks/plans/sketch5-v6-provisional-search-replays-2026-11-21-v2.json)

The helper beat the full update on the first turn of **7/7 episodes**. Its first policy took 0.43–0.45 seconds, with the full enumeration taking 11.1–46.9 seconds. Across 43 affected turns it returned **22** timely policies, changed 16 standby moves, avoided immediate king exposure three times and introduced zero new immediate exposures on the recorded boards. All three avoided exposures had ended real games. In the promotion loss the helper proposed **Kg1–h2** after Black promoted on e1. The recorded f2–f4 lost immediately. The alternative still exposed the king on two sampled roots. All four fast controls finished their full belief update before the helper. [Summary](../results/sketch5-v6-provisional-search-replays-2026-11-21-v2/summary.json) · [Promotion episode](../results/sketch5-v6-provisional-search-replays-2026-11-21-v2/6/result.json)

All 21 missing policies came from **two** episodes. On Black’s turn 38 the helper had zero survivors and full replay found 1,269. On White’s turn 47 it had zero survivors and full replay found 29. The helper never drew a fresh sample after either contradiction. The 22 timely moves fell short of the registered 33 needed for a playing test. The comparison used fixed recorded moves, an off-clock historical prefix and a separate completed full update on each turn for measurement. A live worker would also have to catch up on backlogged turns. These observations motivate letting the helper request a new batch from its previous checkpoint, replaying all intervening private observations before it can publish. A later game fork is needed to count actual points saved. [Black’s 16-turn episode](../results/sketch5-v6-provisional-search-replays-2026-11-21-v2/1/result.json) · [White’s eight-turn episode](../results/sketch5-v6-provisional-search-replays-2026-11-21-v2/3/result.json)

One escape illustrates the uncertainty. At White’s turn 63, g2–g3 avoided the immediate loss on the actual board. In the larger reconstructed set it left the king capturable on 4,979/25,089 positions, compared with 4,145 for the standby g2–g1. Saving one historical king therefore gives limited guidance about the expected points from choosing that move in play. The seven enrolled episodes came from seven losses. On the fixed two-thread panel, all five deadline games converted to wins would have taken 22.5/50 to 27.5/50 if every other game kept its result. Progress toward 37.5/50 will also require changing ordinary search decisions. [Full and sampled exposures](../results/sketch5-v6-provisional-search-replays-2026-11-21-v2/5/result.json)

For the next two-core design, let the helper retain two pieces of state across turns: its small current belief and a cursor into a randomized order of parents at the most recent completed checkpoint. When its small belief empties, it can take previously unvisited parents from that checkpoint and apply **every** subsequent observation and actual own move. Only paths reaching the latest turn enter the search. If the full updater catches up first, it supplies a newer checkpoint and invalidates pending work for the old turn. Tag every suggestion with the turn and private transcript and let the supervisor accept only a complete, current suggestion. The full updater owns its RNG and insertion order. On ordinary fast turns it can cancel the helper when its own move is ready.

Measure time to first usable move with the actual pause/resume supervisor and both workers charged to the clock. The two failed episodes above are development cases. Enroll separate deadline episodes for validation; include fast controls, empty samples and turns where the actual move differs from the planned move. Fork continuations at the first different move, preserving both players’ information and clocks. Report game points and the fraction of ordinary games which reach a fork. These steps distinguish keeping more candidate histories alive from improving the decisions made with them.

### Replaying fresh parents from a checkpoint on the second core

The new prototype keeps the 1,024-parent first sample and its 0.35-second provisional search. If that sample empties, the helper visits previously untried parents from the last completed belief in batches of 64. It replays each actual own move and both private views. It remembers which parent, which view, and which subsequent turn it has reached, including when another turn arrives midway. Only boards reaching the current private view can supply a move. The primary updater owns the ordinary belief and reserve. Refill can spend up to 0.60 seconds from the start of a turn and must leave 0.40 seconds before the helper deadline for search. In this replay prototype the anchor is copied once per episode. Both the copy and sampling time are charged. A live integration could share immutable parent storage. [Checkpoint traversal](../benchmarks/v6_provisional_search/bookmark.inc)

For validation we enrolled all four qualifying first deadline episodes on the submitted v6 side of a separate 50-game match, totaling 20 affected turns. Each is replayed with and without refill on two physical cores, rotating the order. Two known sample-depletion episodes are development cases, and four ordinary openings measure overhead. A native local contract checked that the helper can pause, accept another actual move, reach the new endpoint and avoid revisiting the same parents. The paired replay checks each proposed root against its private view and legal menu, and exact pool membership whenever the primary enumeration stayed below its cap after the anchor. The preregistered gate requires more timely moves with refill, at least 75% timely coverage, at least one actual refill on validation, and the specified checks on immediate king exposure. Historical move sequences are fixed, so the next strength test would fork both players at the first changed decision with their original clocks. [Paired replay protocol](../benchmarks/plans/sketch5-v6-bookmark-replays-2026-11-21-v1.json)

For a live fork, take the snapshot at the last **quiescent turn boundary before** the potentially slow update. The existing fork harness requires one native thread and idle UCI workers there. Forking after a helper has already finished, while the primary solver is busy, cannot reproduce the native state safely. Clone both seats and the referee at the boundary, preserving their beliefs, learned regrets, committed moves, RNGs, board, repetition counts and banks. Run ordinary v6 in one branch and enable the helper in the other. Count every enrolled pair, including those where the updater finishes early and both moves agree. Report conditional outcomes on actual move changes separately. [Existing Linux snapshot implementation](../benchmarks/v6_live_forks/snapshot.hpp)

During play the supervisor must be able to deliver the actual move and new observations to the helper even while the main brain is paused inside an older request. A dedicated input queue per worker provides that. Reject results with the wrong turn or private-transcript identifier. On a quick turn, hand both compute cores back to ordinary refinement as soon as the complete belief is available. On a slow turn, the normal deadline and legal standby remain available while the helper searches. Check that a frozen process gets no opponent-turn compute, that backlog resumes after a different actual move, and that retaining one immutable checkpoint stays within the arena memory limit.

### Checkpoint refill completed on Sketch5

| Private replay sample | A timely searched move without refill | With refill |
|---|---:|---:|
| Two development episodes | 3/24 turns | 24/24 turns |
| Four independent validation episodes | 9/20 turns | 20/20 turns |
| Four ordinary turn-three controls | 4/4 turns | 4/4 turns |

All 11 extra timely policies on validation came from **one** 16-turn sequence. With 2.66 seconds left on White's 34th turn, refill found 22 compatible boards and returned f4–g5 in 0.43 seconds. Standby had chosen b5–b6. Neither move immediately lost the king on the recorded board. Across validation, neither replay arm introduced or prevented an immediate king loss relative to standby. The primary could update that isolated turn in 0.021 seconds once the preceding private history was supplied. The live player had accumulated work on previous turns. This is why elapsed time on one isolated observation cannot measure when a live brain will be ready. Both arms used identical transcripts, seeds, clock inputs and complete reference board counts. After overflow, a valid path can be absent from the primary sample. The private-view and legal-move checks still applied on those turns. [Registered result](../results/sketch5-v6-bookmark-replays-2026-11-21-v1/summary.json) · [Independent paired audit](../results/sketch5-v6-bookmark-replays-2026-11-21-v1/replay-audit.json) · [White’s private continuation](../results/sketch5-v6-bookmark-replays-2026-11-21-v1/3-1/result.json)

For the live test we specified an enrollment rule before evaluating it on the separate 100-game White-opening experiment. Fork at the first clean boundary with at most 30 seconds in the focal bank and at least 262,144 boards in its previous completed search. Both seats must have zero backlog; the previous search result and bank are already available when the fork is taken. The rule enrolled eight games and caught **all five** frozen-v6 games that subsequently reached deadline standby. Three enrolled games had no later deadline and would still count. This qualifies an inexpensive prospective pilot. Count terminal points in both branches on fresh seeds, report the fraction of screened games enrolled, and keep the cost of the additional core, checkpoint copy and stale-result checks on the actual clock. Only five of 100 frozen seats needed deadline standby in this panel, which limits the gain available from changing that path alone. [Enrollment rule](../benchmarks/plans/local-v6-bookmark-fork-admission-2026-11-21-v1.json) · [Per-game audit](../results/local-v6-bookmark-fork-admission-2026-11-21-v1.json)
