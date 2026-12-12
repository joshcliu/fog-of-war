# Fogitos Second Opinion RC1

[Linux checkpoint](../dist/fogitos-second-opinion-rc1.zip) · [Frozen study design](../benchmarks/plans/sketch5-second-opinion-checkpoint-2026-11-14-v1.json) · [All private decisions](../results/sketch5-second-opinion-checkpoint-2026-11-14-v1/gate.json)

Compiled Reach RC2 supplies the primary search. On an eligible turn a second solver sees the same completed belief and private history and draws its own search roots. The first decision stays available while the second solver runs. Both searches share the original clock. The advisor receives the remaining time with a 120 ms reserve. It can run from ply 16, with more than 45 seconds on the clock and a completed pool of 65 to 12,000 boards. Eligibility also requires enough time to pay for the first search again plus 250 ms. Only the primary accepts observations and advances the belief.

When proposals differ, each search supplies values for both moves. The alternative must win on their mean. Missing values or a tie keep the primary. Each scan must also preserve zero observed immediate king risk when the primary has that protection. Both scans use the engine's existing guard, whose fixed seed means they may inspect the same boards. [Selection code](../benchmarks/second_opinion/selection.py) · [Controller](../benchmarks/second_opinion/controller.py)

## Results

| Measure | Sketch5 result |
|---|---:|
| Arena protocol exercised | Eight plies as each color, four own moves each |
| Registered private positions | 48 |
| Played positions | 47 |
| Rebuilt private pool outside the supported range | 1 |
| Usable second searches | 31 |
| Median additional distinct search boards on those turns | 30 |
| Median elapsed time for primary / both searches on those turns | 0.884 s / 1.876 s |
| Smallest time margin on those turns | 0.139 s |
| Different proposals | 8 |
| Decisions changed by the rule | 3 |
| Required before scoring this rule in continuations | 8 disagreements and 4 changes |

All 48 cases finished cleanly on 32 four-logical-CPU lanes, with two concurrent actor starts. Across all eight disagreements, both moves left the king safe from immediate capture on the actual board. In one White position the second search changed c2–c4 to castling kingside. In another it changed d4–d5 to h2–h4. Their longer-term effects remain open. The selector missed its preregistered activity threshold, so it has no full-game score. [Protocol checks](../results/sketch5-second-opinion-checkpoint-2026-11-14-v1/wire.json) · [Replay audit](../results/sketch5-second-opinion-checkpoint-2026-11-14-v1/independent-review.json)

The prototype's first 48-family run had 24 Stockfish startup deadlines and one fully restored but empty private belief that triggered an assertion. Seven usable second searches yielded two disagreements and zero switches. The packaged experiment used different source games and seeds, queued cold initialization, enforced the declared worker ceiling and recorded unsupported reconstructed pools explicitly. [Prototype receipts](../results/sketch5-second-opinion-2026-11-14-v1/gate.json) · [Startup audit](../results/sketch5-second-opinion-checkpoint-2026-11-14-v1/startup-audit.json)

The 94,442,472-byte checkpoint has SHA-256 `32c461d14fd7ee281906d2d1ed94f29d512f1eaa2998c947efaba04526320924`. Its parent archive has SHA-256 `08b311424541e7e8d50c5aee02fb4be6ce73e705e95a6ba376cf5b373c0c4015`. [Linux build receipt](../results/sketch5-second-opinion-checkpoint-2026-11-14-v1/archive.json)

## Matched terminal continuations

A separate diagnostic compares both proposals from **every disagreement in the earlier successful 16-position feasibility study**. Four source games contribute one decision each. For each decision both actions play out from the same hidden position and clock against frozen Fogitos and Misty Resolve, using two matched repeat seeds. That makes 32 branches and four independent position families. The original acting side continues with the frozen release after the forced move. Both players receive their own observations and past moves. This tests whether an independent search brought a better move into consideration. A whole-game trial is necessary to measure the strength of a bot that repeatedly intervenes. [Locked proposals and protocol](../benchmarks/plans/sketch5-independent-search-disagreements-2026-11-14-v1.json)

All 32 branches reached a terminal result. Independent replay checked all 2,618 legal plies and both clocks. Against frozen Fogitos, the primary and alternative each earned 4/8. Against Misty Resolve, they earned 3/8 and 4/8 respectively. The four-family paired 95% intervals for the difference in points per game were −0.375 to +0.500 and −0.188 to +0.563. In the Black position at ply 17 from the Misty-opening game ending 115320106-black, the first search chose a knight from e7 to g6 and the second chose the pawn from g7 to g6. Across four matched settings the pawn won three and drew once. The knight drew once and lost three. The same maneuver has not been tested in other positions. [Paired terminal scores](../results/sketch5-independent-search-disagreements-2026-11-14-v1/comparison.json) · [Independent branch audit](../results/sketch5-independent-search-disagreements-2026-11-14-v1/independent-review.json)

In the g6 example, White's queen on h5 was hidden from Black but occupied h5 on 32/32 roots in each search. The pawn on g6 directly attacked her. A knight on g6 did not. White immediately moved the queen to h4 after every pawn intervention. This suggested a private rule that looks for pawn pushes defended by another pawn and threatening a queen across every sampled board. We implemented it, froze it, and screened 72 different release games. Across 3,217 scanned turns it suggested a change in just three games. All three attacks were real and introduced zero immediate king exposures on the archived boards. Eight different seed families were required before a continuation study. The evidence supports the tactical reading of the example, but the exact pattern fired too rarely to justify another checkpoint. [Private rule](../benchmarks/second_opinion/queen_tempo.py) · [Frozen rule and protocol](../benchmarks/plans/local-defended-queen-tempo-rc1.json) · [Archived choices and audit](../results/local-defended-queen-tempo-rc1/audit.json)

## Full-game checkpoint from the earlier roster

Compiled Small Pool RC1 puts the original complete-small-pool policy on the corrected compiled solver. The launch hook and small-pool policy match the previous small-pool package; the native binary and solver source match Compiled Reach RC2. On an exact, undropped current belief containing 33–64 boards, it requests all of them when at least 300 ms of search time remain. The retained set can still omit the real board after an earlier pruning event. The registered test asks whether faster solver passes make better use of the wider root set at equal turn time. Parent scores come from separate experiments and do not count toward the result.

The Linux ZIP is frozen at SHA-256 `b89326dcb355a80b17c733452cc3713a945cc1282d664988540d10cd2519d558`. Sketch5 must independently reproduce it and match the parent on the opening wire test. Four paired-color short-clock safety games precede 24 fresh 180+2 games each against Auxiliary Recovery and opening-only Misty, with up to 48 disjoint CPU lanes. Advancement requires 15/24 against each, zero forfeits, clean audits and a completed widened search during tournament games. [Playable checkpoint](../dist/fogitos-compiled-small-pool-rc1.zip) · [Protocol and seed list](../benchmarks/plans/sketch5-compiled-small-pool-2026-11-14-rc1.json)

The checkpoint cleared the Linux preflight and scored 3/4 in short-clock safety. Sketch5 completed the full study in 12 minutes 17 seconds. The independent audit matched the before-and-after artifact hashes, replayed the legal moves and checked the candidate's private observations. [Match audit](../results/sketch5-compiled-small-pool-2026-11-14-rc1/independent-review.json) · [Terminal receipt](../results/sketch5-compiled-small-pool-2026-11-14-rc1/terminal.json)

| Tournament opponent | Official W–D–L | Official points | Points in played games | Completed widened turns | Emergency decisions |
|---|---:|---:|---:|---:|---:|
| Auxiliary Recovery | 5–5–14 | 7.5/24 | 6.5/23 | 18 in 7 games | 17/1,035 |
| Opening-only Misty | 13–4–7 | 15/24 | 15/24 | 56 in 18 games | 1/1,164 |

Auxiliary timed out during initialization in one game before the first move. Fogitos had zero forfeits. The Auxiliary score and the opponent forfeit each independently ruled out advancement. The wider search ran on 74 tournament turns. None of its 21 losses ended on a widened turn. Nineteen ended on a normal search decision, and two ended on an emergency decision. These final moves locate the failure; they do not establish what an earlier move would have achieved. [Raw forfeit](../results/sketch5-compiled-small-pool-2026-11-14-rc1/population-auxiliary-118081012-white/game/summary.json) · [All loss positions](../results/sketch5-compiled-small-pool-2026-11-14-rc1/independent-review.json)

Three separate Auxiliary seeds reached the same private position after 1.e4 d5 2.exd5 Qxd5 3.d4 Qa5. Fogitos played 4.Be3 in each, leaving the e1 king open along a5–e1. At the decision its safety check examined all eight current boards. Every legal move exposed its king in at least one of them. Be3 tied for the minimum at one exposure in eight, and had the highest recorded value among the tied moves. In the actual position 4.Bd2 blocked that diagonal, although the private sample rated Bd2 exposed in two of eight worlds. That makes this a test case for how to weight plausible queen moves when every defense carries some risk. The three games count as one distinct position for that question. A fresh test could compare uniform and opponent-policy weights over the same surviving boards, keep a floor on every board's weight, and score the resulting decisions in paired continuations against multiple opponents. [Private decision trace](../results/sketch5-compiled-small-pool-2026-11-14-rc1/population-auxiliary-118081001-white/game/candidate.jsonl) · [Replay](../results/sketch5-compiled-small-pool-2026-11-14-rc1/population-auxiliary-118081001-white/game/replay.json)
