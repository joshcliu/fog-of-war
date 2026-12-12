# Searching the opponent's private reply

The 128-board challenger reached at least 608 solver iterations in 2,926 of 2,927 full-width turns and scored 44/100 against frozen Fogitos v5 at 180+2. To decide where an extra search ply is worthwhile, we tested whether a defender using its own observations could identify replies that our planner undervalues. [Wide-search confirmation](wide-refinement-screen-2026-11-17.md)

## A rook sacrifice that depends on an opponent's mistake

Black considered …Re1, Rxe1, …a1=Q. White's rook can travel back along the first rank and take the new queen. On the actual position our behavioral model assigned 17.4% to Rxa1. A new evaluator searched exchanges from White's visible pieces and found the uncontested nine-point capture. Applying this check across Black's 32 private candidate boards removed the planner's preference for the sacrifice. Its utility margin against Ra8 changed from +0.076 under the original reply model to −0.420 under the tactical defender. In existing paired continuations with v5 playing the subsequent Black turns, Ra8 scored 3/4 and Re1 scored 0/4. The games following Re1 continued with …Kg7, so we queried the promotion separately. [Recorded lines and visibility](../results/local-history-plan-reached-views-2026-11-17-v1/rook-promotion.json) · [Candidate choices](../results/local-private-defender-refutations-2026-11-17-v1/development-choices.json)

The tactical defender checks visible exchanges with up to three recaptures. A threatened player can decline a recapture. Two indistinguishable positions gave the same evaluations. Adding a visible defender to the test queen reduced the gain from nine points to one. The playing rule requires the proposed move to improve on v5 under both the ordinary opponent and the tactical one. [Design](../benchmarks/strategic_options/refutation-design.json) · [Exchange search](../benchmarks/strategic_options/defender_refutation.hpp) · [Mechanics](../results/local-private-defender-refutations-2026-11-17-v1/mechanics.json)

| First-move choice in archived continuations | Development vs v5 | Development vs Resolve | Transfer vs v5 | Transfer vs Resolve |
|---|---:|---:|---:|---:|
| Original v5 move | 21.5/32 | 18.5/32 | 87.5/148 | 77.5/148 |
| Ordinary planner | 15.5/32 | 17.5/32 | 89.5/148 | 79/148 |
| Planner checked by the tactical defender | 18.5/32 | 19/32 | 87.5/148 | 78.5/148 |

The transfer panel comprised 42 starting positions. Fifteen lacked a verified search draw from the acting bot and retained v5’s move. The defender changed 11 first moves. The origin-weighted gain over v5 was 0.30 percentage points with a paired 95% interval from −1.34 to +2.24. This candidate missed its advancement criterion. These scores reuse 128 development and 592 transfer terminal continuations. [Development scores](../results/local-private-defender-refutations-2026-11-17-v1/development-review.json) · [Transfer scores](../results/local-private-defender-refutations-2026-11-17-v1/transfer-review.json)

## What two actual opponents saw

Sketch5 ran Fogitos v5 and historical Misty Resolve in the defender's seat twice each on 30 counterfactual positions from nine original games. Each engine received only its own complete observation stream, own previous moves and clock. Three pairs of positions even produced identical private transcripts, leaving 27 distinct private histories. All 120 actors returned legal searched moves inside their turn budget. The median move took 3.37 seconds on Linux. [Selection protocol](../benchmarks/strategic_options/defender-policy-queries.json) · [Private input and clock audit](../results/sketch5-defender-policy-queries-2026-11-17-v1/independent-review.json)

After …a1=Q both engines played Rxa1 on both seeds. After …Kg7 both chose Rd1 instead. Across the entire panel, the other engine on the opposite seed predicted the defender’s exact move 94/120 times, versus 39/120 for the highest-probability behavioral reply. The origin-balanced difference was +50 percentage points, paired 95% interval +28 to +72. The engines share Misty ancestry and the opponent's actual private history was available for this diagnostic. When the tactical rule found a profitable capture, the actors chose one of its nominated captures in only 26/76 decisions. [All private response votes and probabilities](../results/sketch5-defender-policy-queries-2026-11-17-v1/review.json)

## Using two reply slots

The next version keeps the existing model's first reply and asks a frozen neural model trained on earlier bots' decisions to fill the second slot. It uses four defender-private views and the defender's own intervening move. Search can generate those inputs on each hypothetical line. We keep the complete legal menu and can evaluate boards with very different hidden pieces through the same private input. [Frozen model and training identity](../results/local-population-rollout-policies-2026-11-16-v1/frozen.json) · [Two-slot rule and design](../benchmarks/strategic_options/private-reply-beam.json) · [Implementation](../benchmarks/strategic_options/reply_beam.py)

The model’s two replies covered 53/120 actual choices on the diagnostic set, compared with 56/120 for the ordinary top two. Both included Rxa1. In a separate archive with fitting opening/seed exclusions, the new shortlist covered 21/46 actual Fogitos replies and 24/47 Resolve replies. The comparable ordinary shortlist covered 18/46 and 16/47. Three branches ended before the fourth move. Across 24 distinct transfer origins the gain was 11.5 percentage points, paired 95% interval +4.2 to +19.8. The median local CPU cost for encoding and ranking a single reply position was 0.51 ms. These observations qualify the model to allocate search time. They measure which reply gets investigated, while the following experiment measures the effect on our first move. [Sealed forecasts and scores](../results/local-private-reply-beam-2026-11-17-v1/review.json)

## Did searching a better shortlist change our move?

We added a fifth-ply exchange evaluation to the existing two-turn planner. The original plan still uses all available search roots and assigns the same next move to boards on which Fogitos receives identical observations. For each proposed move, eight paired samples from the weighted boards and first replies get extra depth. The pretrained network chooses where to spend the second reply slot. The original probability of each reply still determines how much the extra evaluation changes the root score. Both allocation rules see the same samples, retain every unexamined branch in the estimate, and perform the same tactical calculation. [Registered method](../benchmarks/strategic_options/reply-beam-plans.json) · [Planner implementation](../benchmarks/strategic_options/reply_beam_plans.py)

| First-move policy on the 24 transfer origins | Against v5 | Against Misty Resolve |
|---|---:|---:|
| Keep the original v5 move | 45/86 | 37/86 |
| Original two-turn planner | 47/86 | 39.5/86 |
| Extend the ordinary two replies | 46/86 | 38/86 |
| Extend the learned shortlist | 46/86 | 38/86 |

The learned allocation changed which reply was searched on 136 of 203 nonterminal sampled fourth-ply branches. It changed **zero first moves relative to the equally deep control**. The median change in the utility gap between our moves was 0.0028. The median distance of that gap from the decision threshold was 0.066. Nine of the 24 origins lacked a verified native draw and retained the original choice in all arms. Among the remaining 15, both deeper planners changed the shallow move once. On the separate 16 development origins the allocation changed on 126 branches, again with identical first moves across the two equally deep arms. The combined Mac engineering pass took a median 132 ms per eligible transfer origin. An initial local path-resolution error during shortlist setup occurred before any forecast was written and was corrected. [Transfer results](../results/local-private-reply-beam-plans-2026-11-17-v1/transfer-review.json) · [Independent scoring](../results/local-private-reply-beam-plans-2026-11-17-v1/independent-points.json)

The strength gate failed. A direct follow-up would apply the two-slot predictor at the **first** opposing reply, where a threat can still change which of our candidate moves is worth pursuing. Allocate further search across boards to branches where plausible opposing replies reverse the ordering of our two moves. First test whether the allocator changes decisions on fresh openings and improves their paired terminal results.
