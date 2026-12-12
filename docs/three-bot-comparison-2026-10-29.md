# Three-bot comparison and coherent hybrid design

The user requested a comparison of frozen Misty, native Adaptive, and the
auxiliary-recovery candidate that scored 58/100, followed by a hybrid informed
by their strengths. The abandoned process-supervised Misty recovery attempt
remains stopped. Both automations remain paused.

## What is actually different

| Component | Frozen Linux Adaptive | Frozen auxiliary recovery (58/100) | Misty v1.6 via MIT adapter |
| --- | --- | --- | --- |
| Main belief | Compatible-state enumeration; capacity one million, resource reductions to at most 4,096 | Same main mechanism, plus independent modeled tracker | Resident Rust enumeration; configured 16-million cap, bottom-K retention |
| Modeled belief | Disabled | Up to 4,096 weighted particles; heuristic opponent-move probabilities with 20% uniform mixture | No equivalent independent modeled backup in this profile |
| Search roots | Up to 256, time-limited construction | Up to 4,096, target adjusted for available construction time | Up to 32 sampled worlds; cannot exceed available distinct support |
| Search | C++ information-set search with predictive regret matching and prior-work reuse | Same search family; mixed uniform/modeled root selection | Rust-backed GT-CFR/Resolve machinery; v1.6 disables structural/subtree carryover |
| Leaf evaluator | Stockfish 14, depth one, FoW terminal handling | Same | Stockfish 18 and FoW king-aware value handling |
| Move selection | Solved policy when available, private-observation heuristic otherwise | Same, with validated current-model transfer after depletion | Purification plus material/king catastrophe checks and opening policy |
| Clock behavior | Whole-turn controller, 35% belief allowance, one-second loop ceiling | Same controller, charged modeled-belief work and transfer | Clock-aware solver target up to five seconds; eager belief work and some finalization are outside that solver limit |
| Known concern | Resource reduction can lose support and leave permanent fallback | Both pools can lose support; greater breadth can dilute search | Large nonempty belief updates can exceed the game clock; guards can disagree with solver choice |

These are whole systems with different work allocations and evaluators. A
head-to-head win cannot identify which row caused the improvement. Misty's
upstream comments describe historical fixes; they are not independent validation
in our MIT environment. The frozen 58/100 bot is **not** the later anytime/upward
adaptive-time variant.

Code anchors: `native/adaptive.hpp`, `native/search.hpp` and the corresponding
frozen sources; the auxiliary candidate's `budget_model.hpp`, `knowledge.hpp`
and `aux_rescue.hpp`; pinned Misty's `p_enum/enumerator.py`, `engine_v2.py`,
`engine_profile.py` and `cfr/time_manager.py`.

## Evidence before the new comparison

- Auxiliary recovery versus frozen Adaptive: 58/100 (53W/10D/37L), zero forfeits,
  paired 95% interval 49–67%. Encouraging; did not meet the advancement criterion.
- Misty versus frozen Adaptive: incomplete at 7/11 (6W/2D/3L), including one
  time loss. No completed strength comparison and no Misty-versus-auxiliary score.
- Process-supervised Misty recovery: failed historical mechanism gate; no games.

Do not pool any of these with the new cohort or rank components from them.

## Registered fresh comparison

Protocol: `benchmarks/plans/sketch5-three-bot-comparison-2026-10-29.json`.
Runner: `benchmarks/run_three_bot_comparison.py`.
Output: `results/sketch5-three-bot-comparison-2026-10-29`.

Each matchup gets 24 games, 12 of each color: Misty–auxiliary, Misty–incumbent,
and auxiliary–incumbent. Six eight-ply smoke games validate the new harness
first. The full games use 180+2, fresh paired seeds, unchanged binaries/flags,
the existing two-core/four-thread Sketch5 lane, and the existing 8 GiB process
address-space ceiling. Timed games stay sequential and matchup order rotates
between rounds. The initial planning estimate is four to six hours, based on
historical durations; it is not a completion guarantee.

This descriptive cohort explicitly counts referee-confirmed move timeouts as
losses and continues, to measure the known frozen Misty limitation without
censoring the sample. Any forfeits disqualify a clean advancement claim. Other
unexpected failures, invalid transfers, artifact drift, incomplete accepted-move
telemetry or clock-accounting errors stop for review. Internal phase-allowance
overruns are recorded separately from actual referee time losses. The original
stopped studies are not resumed or reclassified.

No candidate is automatically promoted or sent to confirmation. Finishing each
eligible matchup with at least 15/24 points, zero forfeits on either side and
clean audits is the existing screen threshold. Require this against both others
before calling a bot a clear screen winner; otherwise report matchup-specific
uncertainty, including possible nontransitive strengths.

## How the results will inform a hybrid

**First-run outcome:** all six smoke games passed. The first full game ended
with a Misty allocation crash: seed 1021101 Black, after 83 plies, with 52.374
seconds at the failed clock prompt. A prior opponent update grew the pool from
2,194,983 to 15,956,987 states (69,948,634 raw successors); the final own-move
update retained 13,870,660. No subsequent opponent-update completion was logged.
Stderr reports failure to allocate 939,524,096 bytes. The registered process
address-space ceiling is 8 GiB; the sampled aggregate process-tree RSS peak was
about 5.90 GiB, a different measurement. The auxiliary opponent used no fallback
or recovery decisions. The outcome is retained as one forfeit loss; the batch
stopped as registered for unexpected process failure, with no rerolls. A separate
memory-budget diagnostic is the next proposed prerequisite for revising Misty.
No conclusion about the best playing algorithm follows from this single game.

Review each player's shortest non-forfeit loss, median-length non-forfeit win,
every forfeit, and recovery followed by renewed depletion. The report generator
selects these before subjective analysis. Use private observations and recorded
own actions to diagnose decisions; full boards are post-decision audit data only.

Classify failures before choosing an intervention:

1. **Support:** the necessary world disappeared before search.
2. **Sampling:** the belief contained it but search did not include it.
3. **Value/search:** search included the relevant possibility but favored a poor move.
4. **Commit:** a later policy or guard replaced the solver's move.
5. **Resources:** belief, search, or finalization consumed the clock.

The existing eight-world seven-ply Misty loss is a development diagnostic for
categories 3/4 only after checking whether the relevant board was in support.
It is not a held-out validation case or evidence that a larger root cap helps.

The provisional architecture is **one current belief interface, one action-value
objective, and one end-to-end deadline**. A belief snapshot carries compatible
states, optional normalized weights, private-history endpoint and exact/approximate
status. A solver consumes that snapshot without hidden truth and publishes a
completed legal policy before optional refinement. The controller charges every
phase and never treats stale or partial belief work as a current posterior.

Misty's search is a plausible solver; the native controller and modeled tracker
provide useful implementation references. Which implementation to retain remains
an experimental question. In particular, the 58/100 result does not establish
that its recovery or heuristic weights caused the gain, and adding weights to
Misty's Resolve objective is not just swapping in a weighted average.

After the comparison, choose **one** bounded foundational change supported by
the diagnosed losses, and preregister its mathematical objective, interface,
invariants, cost, ablation and fresh validation cases. If support dominates,
evaluate a unified bounded belief update rather than cascading two independent
bots after failure. If supported tactical losses dominate, inspect the objective
and commit path before changing belief storage. If clocks dominate, make the
relevant algorithm interruptible and measure useful completed work. No untested
bundle is called “best of all three.” Any hybrid needs new safety/strength games,
100-game confirmation, replication and other-opponent checks before promotion.
