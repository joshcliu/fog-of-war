# Which fresh boards deserve more search?

The faster updater frees time, but v7 still has to decide which compatible boards deserve a reply search. The overnight study compares two ways to allocate that work against frozen submitted v7 at 180+2. The first changes how the bot counts boards. The second changes how it selects boards for deeper search. [Sealed protocol](../benchmarks/plans/sketch5-v8-overnight-root-representation-2026-11-25-v3.json)

A carried path contains history that can affect the opponent's perspective. Several paths can reach the same board. Ordinary v7 counts all the paths matching our observation toward its target. One candidate preserves every path but counts distinct boards when deciding how many more to request. For example, if 200 paths cover 100 boards, it asks for up to 156 additional compatible boards to reach a target of 256. The ordinary refill asks for 56.

The other candidate scouts up to the ordinary 256 target. For each fresh board it evaluates our legal moves and records how much each would give up relative to the best move on that board. Two boards can look very different yet recommend essentially the same decision. When there are more than 64 scouts, it selects 64 that cover different move valuations and transfers each discarded scout's sampling weight to its nearest representative. On a turn where selection runs out of time or the move menus differ, the solver uses every scout. Carried paths stay available. A random-selection control pays the same scouting cost and uses the same rule to transfer weight. [Selection code](../benchmarks/v8_overnight_roots/profiles.inc)

| Arm | What gets deeper search | Games |
|---|---|---:|
| Ordinary 64 | Carried paths plus the ordinary refill toward 64 | 300 |
| Ordinary 256 | Carried paths plus the ordinary refill toward 256 | 300 |
| 256 distinct | All carried paths plus a refill based on distinct boards | 300 |
| Random 64 after scouting | All carried paths plus up to 64 random fresh representatives | 300 |
| Move values, 64 after scouting | All carried paths plus up to 64 fresh representatives selected by move valuations | 300 |

Each arm plays the same 75 natural-start seed pairs and 75 distinct four-ply opening pairs, one game in each seat. The clock pays for both scouting and selection. The study records terminal points, points by seat and start type, forfeits, expansions, distinct boards, construction cost, and the number of fresh boards for which search found a reply to the chosen move. The primary outcome is full-game points. A candidate needs at least 180/300, a two-color opening-block 95% lower bound above 50%, actual use of its new mechanism, and a forfeit-free panel. The distinct-board refill must beat ordinary 256. Selection by move values must beat all three relevant controls. At most one qualifies for 400 independent games, with a threshold of 240/400 and a lower bound above 50%.

The earlier 800-game width/time study gets an independent 400-game confirmation if an arm meets its original gate. This uses the same Linux executable that achieved the screen score, and the same distribution of four-ply starts on fresh openings. A successful confirmation saves the binary hash, flags, release reference and protocol. [Width/time study](v7-distinct-search-roots.md#november-25-comparison-of-wider-roots-and-search-time)

In a local fixed-work replay over nine private decisions per arm, each 64-representative policy reduced the fresh set on six turns. The valuation selector retained 444 of 1,430 scouts in total. On those short histories, counting distinct boards drew no additional scouts. A longer fixed-work replay used the first four archived Black games by ID and the first 12 Black decisions in each. Counting distinct boards added 17 fresh boards across six of those 48 decisions. The full matches measure how often that difference matters to the result. [Private replay evidence](../results/local-v8-overnight-root-refill-private-2026-11-25.json)

The previous White-only sighting candidate scored 100.5/200 with zero forfeits. Its White seat earned 58/100, including 24.5/50 from natural starts and 33.5/50 from prescribed openings. The White seat of the matched v7 control scored 27.5/50 and 24/50 respectively. This is why the representation study includes both start types. [Completed sighting results](../results/sketch5-v8-sighting-refinement-rc3-2026-11-25-v1/result.json)

The first Linux width preflight stopped before any scored game. On the single high-bank decision, the assertion checked both the one-second grant and a positive count of expansions started during that grant. Its log did not save which condition failed. The replacement uses the same archived Linux binary, all 800 original unplayed fixtures, a normal playing lane and four fresh private histories per root setting. It records per-turn grants and expansions before checking them. Both two-second arms must receive the full extra second on all four eligible turns and publish extra nodes on at least three. Fixed-work, low-clock and one-second controls must publish zero late nodes. In the local mechanics run all eight eligible turns produced additional expansions. The game score will determine whether the extra work helps. [Width preflight amendment](../benchmarks/plans/sketch5-v8-root-width-time-800-2026-11-25-v3.json)

The Black board-weight replication completed all 384 starts. Across 241 positions where the alternative qualified, the original earned 101.5 points and the new move earned 98.5. There were 54 improvements, 58 worse outcomes and 129 ties between branches, with zero forfeits. The paired 95% difference interval was −8.5 to +6.0 percentage points. [Final fork results](../results/sketch5-v8-black-weight-replication-2026-11-25-v1/result.json)

The both-color sighting job took the server after the unsuccessful width preflight. The overnight dispatcher stages both corrected protocols under the source lock after that job. Their original game rosters are preserved. The ordinary Sketch5 worker serializes studies and each study plays in parallel on admitted lanes. [Handoff state](../results/local-dispatch/sketch5-v8-overnight-root-representation-2026-11-25-v3/state.json)

Both-color sighting completed its 600 main-panel games. The refinement scored 97.5/200 (55.5 as White and 42 as Black), sighting alone scored 100/200, and the focal v7 controls scored 94/200. All three were forfeit-free. The refinement missed the 120/200 gate. The width and representation jobs were subsequently registered on Sketch5. [Sighting study](../results/sketch5-v8-sighting-both-seats-2026-11-25-v2/result.json)

The revised width preflight passed on Sketch5. With 256 roots the extra second produced 154, 1, 4 and 575 additional expansions on the four private decisions. With the extra 128-board refill the counts were 391, 307, 327 and 0. Both long-window variants received the full second on all four, and the one-second and low-bank controls produced zero late expansions. Both parity checks passed and the 800 games started on 40 lanes. [Linux mechanics](../results/sketch5-v8-root-width-time-800-2026-11-25-v3/root-mechanics.json) · [Game roster](../results/sketch5-v8-root-width-time-800-2026-11-25-v3/match-roster.json)

## Completed overnight results

All 2,300 main-panel games finished against submitted Fogitos v7, with zero forfeits. Both startup audits passed. Neither study qualified a candidate for its 400-game confirmation.

| Width and search window | White / 100 | Black / 100 | Total / 200 | Mean expansions per search |
|---|---:|---:|---:|---:|
| 256, 1s | 56.5 | 44 | 100.5 | 2,141 |
| 256, 2s | 69.5 | 44.5 | 114 | 3,000 |
| 256 plus up to 128 fresh, 1s | 51.5 | 38.5 | 90 | 2,181 |
| 256 plus up to 128 fresh, 2s | 57 | 54.5 | 111.5 | 3,021 |

The best fixed arm scored 57%, with a two-color, opening-paired 95% interval of 51.5–62.5%. It missed the preregistered 120/200 requirement. The paired effect of the longer window was +6.75 percentage points at ordinary 256 (95% interval −1.5 to +15.0), and +10.75 points with the extra refill (+1.5 to +20.25). Comparing the two wider-root settings at 2s gave −1.25 points for the extra refill (−10.0 to +7.5). [Width results and paired contrasts](../results/sketch5-v8-root-width-time-800-2026-11-25-v3/result.json)

At 1s on a separate set of 150 matched two-color opening/seed blocks, ordinary 256 led with 161.5/300. Selecting 64 fresh representatives by move values scored 155, selecting them randomly scored 147.5, ordinary 64 scored 146, and refilling toward 256 distinct carried boards scored 138.5. The distinct-board intervention finished 7.67 percentage points behind ordinary 256 (paired 95% interval −15.17 to −0.17). It drew 77,740 boards above what the ordinary on-history path count would request across its own searches. [Representation results and checkpoints](../results/sketch5-v8-overnight-root-representation-2026-11-25-v3/result.json)

An exploratory recombination of ordinary 256 at 2s as White and the extra refill at 2s as Black gives 124/200 from the existing width-panel rows. The color rule was identified after viewing the scores. A new test would have to fix that rule first and use fresh opening/seed blocks.

## Prospective test of the color rule

Both colors use the archived faster updater, a target of 256 roots, and up to two seconds of solver and expansion work after tree construction. White uses ordinary refill. Black can request up to 128 additional distinct boards. The executable wrapper chooses the policy from the playing seat.

The primary comparison plays 200 fresh four-ply openings once in each color against submitted v7 at 180+2. An additional 200 Black games turn off the extra refill on the same openings with the same per-seat seeds. Pairing Black with its control measures how much the extra boards contribute. The primary gate requires at least 240/400, an opening-paired 95% lower bound above 50%, zero forfeits in the primary games and trace evidence that the extra time and boards were used. Fresh independent replication follows a pass. The 124/200 used to choose the rule stays separate. [Frozen protocol](../benchmarks/plans/sketch5-v8-color-width-600-2026-11-25-v1.json)

The fresh test finished at 200.5/400 against v7. White scored 106/200 and Black scored 94.5/200. The two-color opening-paired 95% interval was 45.4–54.8%. Ordinary Black scored 99/200 on the same openings at the same two-second window. The extra refill changed Black's score by −2.25 percentage points (paired 95% interval −11.0 to +6.5). All 600 games finished without a forfeit. [Final results](../results/sketch5-v8-color-width-600-2026-11-25-v1/result.json)

The earlier width test asked a different question. Keeping the extra refill fixed and increasing the search window from one second to two raised Black from 38.5 to 54.5 points across 100 matched openings (exploratory paired 95% interval on the difference +4 to +27.5 percentage points). At ordinary width Black moved from 44 to 44.5. These seat-specific intervals do not adjust for selection across arms. In the fresh two-second panel the extra refill increased fresh boards per Black search from 65 to 138 on average. Boards on which the engine expanded a White reply to the move Black eventually played increased from 15 to 22. Mean solver iterations fell from 972 to 908. [Paired seat contrasts and replay counts](../results/local-v8-black-width-search-review-2026-11-25.json)

In game 882420153, Black played 23…Qc2 with 165 seconds in the bank. White played Qxc2. An independent reconstruction using only Black's observations and earlier moves matched the logged belief sizes for all 23 decisions. The e2 square was hidden. Of 66 compatible boards, 25 contained a white queen on e2 and 12 permitted Qxc2 with no immediate recapture. These are board counts. The search trace records 624 solver iterations and a reply expansion on 18 of its 63 fresh roots under its chosen move. It does not identify the per-board probability of Qxc2. This example motivates testing whether an extra second can find an opponent's strongest reply before committing to a move. [Private trace](../results/sketch5-v8-color-width-600-2026-11-25-v1/match/v7-882420153-challenger-black/black.jsonl.gz) · [Reconstruction script](../benchmarks/v8_color_width/queen_offer_review.py)
