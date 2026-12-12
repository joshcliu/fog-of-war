# What the sampled boards tell Fogitos about losing its king

The deadline-driven 128-root bot, Memory Growth RC4, tied frozen v5 at 12/24 despite reaching a median of 20,023 tree nodes. We tested two assumptions behind spending more compute. First, does the bot overlook what an alternative move would expose? Second, if it could play each alternative out once, would the result guide a repeat of the decision? [128-root match and timings](memory-growth-match-results-2026-11-18.md)

## One private distribution across the actual menu of moves

We retained the exact boards sampled by v5 and computed which legal moves would expose our king on each board. A single fitted model gives the boards weights using that pattern, visibility history and piece geometry. One quarter of the mass stays uniform. To train, we rewarded roots with the same pattern of threats as the referee position, using the closest pattern when none matched. The actual board is available as a training label and for retrospective scoring only. This experiments with the objective used to weight boards. The earlier [marginal study](root-marginal-development-results-2026-11-13.md) trained for piece placement, and the [threat sampler](misty-threat-strata-2026-11-11.md) changed which roots were present.

After excluding overlapping seeds and eight-ply openings, Sketch5 trained once on 489 eligible turns from 72 games. The model was sealed before checking predictions on the 48- and 62-game held-out panels. The run used 24 CPU workers. Every sixth own turn from move seven through ply 120 was considered. The panels excluded 17 and 31 sampled turns respectively because the broad safety scan was incomplete, absent, or fewer than two roots were logged. These data cover searched positions with usable beliefs. [Registered design](../benchmarks/full_belief/tactical_mass_design.json) · [Linux model and training record](../results/sketch5-tactical-mass-2026-11-18-v1/model.json)

| Mean Brier error, lower is better | 48 games, all moves | 62 games, all moves | 48 games, roots disagree | 62 games, roots disagree |
|---|---:|---:|---:|---:|
| Existing root frequencies | .00757 | .00892 | .09394 | .11088 |
| Equal weight per distinct pattern of threats | .01483 | .01509 | .18392 | .19004 |
| Learned board weights | .00718 | .00872 | .09052 | .10914 |
| Existing independent safety scan, up to 1,000 worlds | .00727 | .00907 | .08874 | .11123 |

Games were averaged within independent groups of seeds or openings. The first panel had 20 such groups and the second had 21. The learned model reduced overall error versus the root frequencies by .00039 and .00019 respectively. The paired 95% intervals were [.00010, .00085] and [−.00029, .00075]. On contested moves the existing broad scan had lower error on the first panel. The model missed both registered requirements for proceeding. No game used the new model. [Per-panel scores](../results/sketch5-tactical-mass-2026-11-18-v1/review.json)

An independent native attack scanner checked all 23,347 legal alternatives at 738 turns. Of 936 moves that exposed our king on the actual board, at least one sampled board warned about 935. Many legal alternatives share the same position. These counts measure one-reply coverage, with no implication that the bot knew the real board or reliably anticipated attacks several moves out. On 359 of 738 turns, every root agreed on every immediate exposure. Two actually safe alternatives in the two panels were unanimously marked unsafe. [Independent audit](../results/local-tactical-mass-audit-2026-11-18-v1.json)

* At ply 60 of game 659117130, none of the 32 roots warned against moving the White king from g2 to f1. The independent scan found 86 warnings in 1,000 boards. White played Kg1 safely and the game continued for another 46 plies. [Game](../results/sketch5-wide-refine-confirm-2026-11-17-v1/wide/population-659117130-black/game/replay.json)
* At ply 108 of game 659117131, the selected Kh5 lost immediately. Five of 32 roots and 266 of 1,000 independently sampled boards already warned against it. The new model reduced the estimate from 15.6% to 13.5%. The safest alternative in the independent sample still exposed the king on 221 boards. White was down 15 material points. This is the one actual fatal choice at the sampled turns, and is insufficient to compare playing policies. [Game](../results/sketch5-wide-refine-confirm-2026-11-17-v1/wide/population-659117131-black/game/replay.json)

## Does one terminal rollout tell us which move to play?

We separately reanalyzed the previously audited [two-action continuation experiment](twin-action-advantages-2026-11-18.md). The player received identical observations and had the same time in two different hidden situations. Each proposed move was played against the same opponent with two different seeds. For this retrospective diagnostic we used the results of one seed to pick a move and scored it on the other. Ties retained the reference move selected on the first hidden situation. We measured whether knowing how each action performed once would generalize, both when the hidden situation was matched and when it differed. [Design fixed before computing these contrasts](../benchmarks/full_belief/repeatability_design.json)

| Selector using the other seed's returns | Point gain over reference, 31 complete families | Paired 95% interval |
|---|---:|---:|
| Same opponent and same hidden situation | 0.00 percentage points | −2.42 to +2.82 |
| Same opponent and other hidden situation | +0.81 | −4.03 to +5.85 |
| Same opponent, average of both situations | +0.60 | −3.83 to +5.44 |

Averaging versus using the other situation alone yielded −0.20 points per hundred decisions (interval −2.62 to +2.22). The 32nd family had one known opponent startup failure. Assigning the missing outcome a loss, draw or win kept the two-situation advantage over the reference at +0.59 points per hundred. The original engine sampled full games to terminal, with all later decisions and clocks still in play. A single terminal result per action was a noisy teacher even when the hidden state and opponent were matched. This diagnostic leaves open whether shorter value estimates or more repeats would help. The analysis initially assumed the reference move must be the recorded native choice on both hidden situations. The protocol designates the first one as the reference. The check was corrected before computing contrasts. [Paired comparisons and missing-outcome sensitivity](../results/local-hidden-situation-transfer-2026-11-18-v1.json)

**Next experiment.** Estimate how many independent continuation pairs are needed to rank two moves reproducibly on identical private histories. Give two disjoint groups of seeds the same two actions, hidden situations, opponents and clocks. Rank the actions with one group and measure terminal points on the other, recording uncertainty over original openings. Compare a short-search value forecast with terminal-rollout averages at the same wall time. Only a reproducible action advantage would justify wiring this estimate into Fogitos. Full-belief exhaustion and multi-move traps remain separate questions.
