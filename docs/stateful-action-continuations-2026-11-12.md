# Paired continuations from on-policy private checkpoints

The cold-reconstruction action study mixed historical score readouts and changed
belief/evaluator states. Controller checkpoint V3 now preserves nine tested
follow-up decisions exactly, and its cold control changed a move. The next
question is whether the bot's actual selected action is reliably better than its
highest-ranked legal alternative under explicit continuation policies.

## Source positions and actions

Generate twelve fresh self-play episodes from the normal starting position,
using separate private controllers for White and Black. Target plies are fixed
at 16/17/24/25/32/33/40/41/48/49/56/57. Stop each source episode at its target
or earlier official termination. No public replay downloads or external bots
are used in this study. Each controller receives only official private
observations and its own chosen moves. Referee truth is reserved for simulation
and post-decision audit, never action proposal or eligibility filtering.

The diagnostic policy is the frozen Linux v5 search/rules/clock-protection chain,
with the already qualified native checkpoint API. It uses 128 search iterations
per searched move, a 20-second search allowance, and complete private updates in
4,096-item chunks under a 120-second per-observation bound. Opening-book actions
and legal emergency decisions remain enabled and counted. Optional raw material
and catastrophe commit guards are bypassed equally; the king guard is retained.
This is not the production timed policy. There is no competitive game clock;
180+2 inputs and replay clocks are placeholders, not timing-strength evidence.

At the fixed target, make the bot's original search decision and checkpoint both
controllers before applying the move. Eligibility requires a completed searched
decision, two nonempty private beliefs, and a distinct legal scored alternative.
Choose the alternative by highest solved-policy probability, then highest
historical action value, then lexical UCI. Eligibility must not use true-board
coverage, future outcomes, opponent actions or referee material. Preserve every
ineligible/early-terminal source episode; do not replace or extend its target.

Before continuations, restore both controllers in independent processes. Apply
the original move and compare up to two subsequent decisions against the still
live original actors, without reseeding. Private state, sampled roots, policy,
values, final moves, RNG and cumulative evaluator query histories must match.
All performed comparisons must pass. Require at least four eligible parents and
six total matched follow-up decisions among selected parents. Select at most
eight eligible parents in fixed source-index order, before continuation outcomes.

## Interventions and outcomes

For each selected parent, compare its original action and alternative under eight
paired future-search seeds (64–128 continuations). Each branch restores both
checkpointed private controllers and replays their completed UCI histories.
Only the pending own action is replaced. For diversity, reseed each player's
future Python root/search RNG once at the branch point, identically across the
two action branches. Keep native belief sampling state, evaluator history,
blueprint/book/caches and all other saved state. This explicitly defines a
randomized continuation policy; it does not claim to recreate the historical
future or a minimax/belief-wide action value.

Play until official termination or absolute ply 256. A cap is censored, never
silently converted to a draw. Preserve every source choice, unavailable state,
emergency, failure, repeat, trace and outcome. Infrastructure, query replay,
provenance or integrity failure stops admission and fails the study; no retries.
Finish all declared continuations before examining preference recommendations.

The primary descriptive comparison is original-action points minus alternative
points within each paired seed, then averaged equally across parent episodes.
Report each parent's two scores, paired differences, first/last four-seed split
stability and a parent-bootstrap 95% interval. With censoring, report score bounds
and do not impute a winner. This small diagnostic may identify reproducible
action-ranking errors to investigate; it cannot promote a bot or train a model.
No threshold changes, automatic training, strength games or arena upload follow.

## Resources and audits

Thirty-two disjoint four-logical-CPU lanes, two admitted startups, no GPU, 8 GiB
per worker and 64 GiB aggregate RSS watchdog. Parent workers have at most four
actors; continuation workers have two. Parent/rollout limits are 1,800 seconds;
the whole study has a 14,400-second bound. The parent owns source and compute
locks. All native/payload/runtime inputs and new source files are pinned.
Keep snapshots, full private RPC, original queries, referee replays, planned task
identities, process exits and measured resources. Independently recheck legal
actions, private views, outcomes, state restoration, branching interventions,
source hashes and all score calculations before drawing conclusions.
