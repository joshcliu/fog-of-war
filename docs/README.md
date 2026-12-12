# Documentation index

For a new collaborator: [overview](../README.md) → [architecture](architecture.md)
→ [research status](research-status.md) → [development](development.md).

The [course report](../output/pdf/fogitos-report.pdf), [release index](../releases/README.md), and [experiment guide](research-status.md) cover the project through December.

## Historical research guides

- [Search time scaling and the paper-based Obscuro comparison against v5](search-clock-and-obscuro-reconstruction-2026-11-18.md)

- [Checkpoint retrospective, full-game comparisons and the next research decision](checkpoint-retrospective-2026-11-18.md)

- [Current Misty issue cohort: private-history game review](misty-issue-cohort-live-review-2026-11-11.md)
- [Partial-pruning feasibility: exact updates, insufficient measured savings](misty-partial-refinement-2026-11-11.md)
- [Direct cold replay: no compatible current witness within eight seconds](misty-cold-replay-2026-11-11.md)
- [Shared move-budget bound: correct prerequisite, insufficient extra pruning](misty-shared-move-budget-2026-11-11.md)
- [Repetition reply bounds: known draw detected, 50 ms completeness gate failed](misty-repetition-reply-2026-11-11.md)
- [Indexed repetition: all87applicable queries completed; search integration pending](misty-indexed-repetition-2026-11-11.md)
- [Exact belief-filter ordering and pending Linux qualification](misty-observation-order-2026-11-11.md)
- [CPU self-play league: completed generalization failure](selfplay-cpu-league-result-2026-11-11.md)

- [Material guard scheduling: less work, completed-decision parity, strength untested](misty-material-guard-scheduling-2026-11-04.md)
- [Larger retained belief: isolated private-history diagnostic](misty-belief-capacity-2026-11-04.md)
- [Deterministic own-event fusion: reduce pending queue work](misty-own-event-fusion-2026-11-04.md)
- [Larger search trees: mechanism passed, mandatory-scan scheduling failure](tree-capacity-2026-11-04.md)
- [Deeper search plus refinement: mechanism, failed gate and deadline tradeoff](deep-refinement-2026-11-04.md)
- [Fresh likelihood advisory: availability passed, strength untested](likelihood-shadow-2026-11-04.md)
- [Opponent prior: better observation prediction, coverage gate failed](observation-prior-2026-11-03.md)
- [Continuation evidence: synthetic gap confirmed, historical activation gate failed](continuation-evidence-2026-11-03.md)
- [Equal-size root sampling: V1 withdrawn, V2 usefulness gate failed](balanced-root-sampling-2026-11-03.md)

- [Action-disagreement sampling: useful stratification, failed extra weighting](action-disagreement-sampling-2026-11-03.md)
- [Early-guard safety evidence and the frozen validation roster](early-guard-safety-review-2026-11-03.md)
- [Early scan plus larger search: local safety, Linux preparation, and 61-game review](capacity-early-safety-2026-11-04.md)
- [Danger-weighted sampling: two completed negative diagnostics](danger-weighted-sampling-2026-11-03.md)
- [Four normal-clock local games: natural fallback diagnostic](fallback-live-local-diagnostic-2026-11-03.md)
- [Location memory's failed gate and the prepared shield/captor comparison](location-memory-local-research-2026-11-03.md)
- [Next strong-bot architecture and evidence](strong-bot-blueprint-2026-11-01.md)
- [Implementation prompt for the bounded Misty foundation](strong-bot-implementation-prompt-2026-11-01.md)
- [Bounded Misty implementation and first validation failure](misty-bounded-foundation-2026-11-01.md)
- [Evidence archive, restoration, and exclusions](artifacts.md)
- [Benchmark organization and selection rules](../benchmarks/README.md)
- [Independent belief preservation implementation](belief-preservation-implementation-2026-10-27.md)
- [Belief preservation game analysis: capacity stalls and delayed recovery](belief-preservation-game-analysis-2026-10-27.md)
- [Compact knowledge and robust backup search: design and first implementation](compact-belief-search-design-2026-10-28.md)
- [Compact backup loss analysis: capture facts, scenario ambiguity and saturated values](compact-belief-loss-analysis-2026-10-28.md)
- [The 4,096-board experiments, 100-game result, and gameplay tuning review](4096-experiment-inventory-2026-10-28.md)
- [Belief preservation literature review](belief-preservation-research-2026-10-27.md)
- [Close reading: Obscuro's full belief versus depleted search samples](obscuro-belief-exhaustion-close-read-2026-10-28.md)
- [Current literature: Obscuro, newer engines, and next research directions](fow-literature-update-2026-10-28.md)
- [Casual human play](casual-play.md)
- [Upstream provenance and licensing](provenance.md)
- [Original reproduction fidelity](obscuro-fidelity.md)

## Dated research reports

- [Dynamic timing on frozen Misty Idle Budget](misty-time-allocation-2026-11-04.md) — isolated 2/4/6-second profiles, local mechanism evidence, and gated Linux safety/strength cohort.

These retain the decisions and uncertainty known when written. Their “next” or
“running” language is historical; use the current status page and fresh remote
status for operational decisions. Never launch a job solely from a dated note.

| Period / topic | Report |
| --- | --- |
| Initial approach and rules | [Plan](plan.md), [gameplay](gameplay.md), [validation](validation.md) |
| Initial experiments | [Experiment overview](experiment-2026-10-20.md) |
| Python/native reference | [Reference benchmark](obscuro-reference-benchmark-2026-10-20.md), [C++ port](cpp-port-2026-10-20.md) |
| Clocks and profiling | [Native/clock study](native-and-clock-study-2026-10-20.md) |
| Sampling and support loss | [Belief sampling](belief-sampling-study-2026-10-20.md), [checkpoint recovery](checkpoint-recovery-2026-10-20.md) |
| Opponent knowledge | [Knowledge study](knowledge-study-2026-10-20.md) |
| Roots, latent threats, learned leaves | [Search/value study](search-and-value-study-2026-10-20.md) |
| Public arena scouting | [October 20](arena-scout-2026-10-20.md), [October 21](arena-scout-2026-10-21.md) |
| Time and Stockfish depth | [Time management](time-management-2026-10-21.md), [adaptive depth](adaptive-depth-2026-10-22.md) |
| Server migration and calibration | [Sketch5 compute](sketch5-compute-2026-10-25.md) |
| Ongoing research record | [Roadmap/log](research-roadmap-2026-10-25.md), [fog evaluator data](fog-evaluator-data-next-2026-10-25.md) |

The [historical instruction log](history/research-instructions-through-2026-10-27.md)
retains old authorizations and superseded job states. Current operating rules live
in [AGENTS.md](../AGENTS.md). [AI_USAGE.md](../AI_USAGE.md) records AI contributions.

- [Bounded Misty scheduling revision](misty-scheduling-2026-11-01.md) — targeted continuation scheduling and preregistered validation.

- [Batched belief continuations](misty-batching-2026-11-01.md) — V3 throughput hypothesis and fresh validation.

- [Local checkpoint recovery and emergency search](checkpoint-recovery-local-research-2026-11-03.md) — eight private histories, three one-second search probes, a failed recovery gate and a concrete guard regression.

- [Strict recovery continuations, checkpoint scheduling and tactical validation](dfs-recovery-local-research-2026-11-03.md) — two completed recovery batches and a 647-decision policy replay; negative results and the case for frozen failure fixtures.

- [Frozen failure fixtures and reachability pruning](reachability-recovery-local-research-2026-11-03.md) — five matched natural failures, passed exact-set checks, a failed recovery gate and post-decision hidden-king coverage.

- [Exact state reuse in recovery](state-reuse-recovery-local-research-2026-11-03.md) — repeated hidden-history subproblems measured, safe caching verified, but matched recovery still failed; earlier bounded rescue did not replicate with fresh seeds.

- [Capture facts and emergency-policy regressions](capture-facts-emergency-review-2026-11-03.md) — 108 historical games, correct but unused deductions, and a concrete hidden-queen shielding failure in the private emergency heuristic.

- [Quiet king shields and branching continuations](king-shield-local-research-2026-11-03.md) — a passed 356-decision mechanism gate, controller/deadline checks, preserved harness errors, and mixed tactical continuations; no strength claim.

- [Hidden-captor location knowledge](hidden-captor-local-research-2026-11-03.md) — conservative type sets, 421 audited location facts, three additional validation saves and mixed branching continuations; separate Linux preflight prepared.

- [November 5: 150-game arena survey and runtime audit](arena-v3-survey-2026-11-05.md)
- [November 5: Fogitos v4 EP repair readiness](fogitos-v4-ep-repair-2026-11-05.md)
