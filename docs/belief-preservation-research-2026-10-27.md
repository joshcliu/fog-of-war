# Preserving compatible boards under time limits

Pruning the main compatible-position set is a credible cause of persistent belief failure in our adaptive bot. The next useful investigation is to locate exactly where compatible histories disappear, then test deferred processing of preserved hypotheses. More search over an already incomplete set cannot restore its missing possibilities. The evidence does not yet establish pruning as the cause of every depletion or most losses.

This is a literature review and experiment design, dated October 27, 2026. No candidate, default, running protocol or automation changed. The Sketch5 status command failed during this review; the last locally verified adaptive timing screen remains a partial result, not a current status report. No remote job was launched or restarted.

## What the literature preserves

| Source | Relevant mechanism | Implication for our design |
|---|---|---|
| [Obscuro, Zhang and Sandholm, v2, Section 3 and Appendix D](https://arxiv.org/html/2506.01242v2) | Maintains all compatible positions, samples search roots, and carries relevant prior search. Its AI-versus-AI search allowance excludes enumeration time. | Separate persistent knowledge from the expensive subset searched. Our total clock makes exhaustive tracking harder to reproduce directly. |
| [Subgame solving without common knowledge, 2021, Appendix D.3](https://arxiv.org/html/2106.06068#A4.SS3) | Replenishes lost search particles from an exact set. Adds an information-discovery incentive when that set becomes expensive. | Root depletion and underlying support depletion are different problems; information gathering is a separate possible intervention. |
| [StrangeFish2 author implementation](https://github.com/ginoperrotta/reconchess-strangefish2/blob/master/strangefish/strangefish_mht_core.py) | Stores unexpanded boards in a backlog and revisits them when the active set becomes small. | Defer a hypothesis instead of permanently deleting it for a time limit. |
| [Penumbra / DSMCP, Clark, 2021, Algorithm 4 and Section 5](https://arxiv.org/html/2110.01810) | Keeps possible world states separately from particles representing opponent information states; filters past particles and replenishes them. | A learned particle distribution benefits from a separate source of compatible worlds. Its particles are not simply our single-board particles. |
| [Darkboard, Ciancarini and Favini, IJCAI 2007, Section 2](https://www.ijcai.org/Proceedings/07/Papers/394.pdf) | Compact metapositions deliberately represent a superset of the compatible states. | An alternative to losing possibilities is retaining extra, possibly impossible ones. This trades precision for coverage and needs different inference machinery. |
| [Neural Network-based Information Set Weighting, 2024, Section VIII-A](https://arxiv.org/html/2407.05864v1) | Maintains an information set and learns weights over its boards. | Better ranking alone cannot regenerate a board excluded from its input set. |

Only the first two papers concern the same Fog of War / dark-chess setting. Reconnaissance Blind Chess provides chosen sensing regions and different move feedback. Kriegspiel provides referee feedback under different rules. Their state-management ideas are relevant; their sensing choices, timing assumptions and performance results do not transfer directly.

## The most useful implementation detail

StrangeFish2's public core stops its foreground expansion around a configured board-set threshold of 1,000 and stores remaining parent boards. It attempts replenishment below 30 active boards. Those are its constants, not proposed values for our bot. The [backlog implementation](https://github.com/ginoperrotta/reconchess-strangefish2/blob/master/strangefish/utilities/board_set_backlog.py) records subsequent capture, sensing and own-move feedback, then propagates one stored parent through those events. It prioritizes the most recent backlog. Its core also uses opponent-turn processing, which we must not assume is available in our course environment.

This suggests a distinct experiment: produce complete current histories incrementally from a preserved frontier. A current compatible descendant can be useful before all descendants of every archived board are enumerated. The deferred frontier must remain recoverable, and each board offered to search must have passed every observation and own move through the current turn.

It is not a guarantee of prompt recovery. A backlog can grow, one parent can have many descendants, and exploring parents in a particular order can bias the active sample. A bounded implementation must report when it loses coverage or cannot catch up. Old boards must never be treated as current positions without replaying the intervening events.

## What our code and completed experiments establish

The frozen adaptive timing candidate's [main controller](../results/sketch5-adaptive-search-time-2026-10-27/candidate/native/adaptive.hpp) reduces the main pool after an enumeration deadline or capacity exception, then retries. The retained set is at most 4,096 boards, with further reductions possible under clock pressure. The pool can grow again afterward, but it is no longer exhaustive. A separate low-clock path also reduces it. The [auxiliary model](../results/sketch5-adaptive-search-time-2026-10-27/candidate/native/budget_model.hpp) retains at most 4,096 weighted boards and can independently lose support or invalidate on deadline.

The current search's up-to-4,096 root target is separate from both retention limits. Sampling roots does not itself delete main-pool entries. An empty update and an unfinished update can both disable the main tracker, so those causes must be counted separately.

In the already inspected development game 81501 White, main updates hit deadlines before move 21, then the observed main/auxiliary supports contracted from 118/1 to no usable support. Fifteen consecutive heuristic decisions followed. This motivates tracing the first lost compatible history; it does not prove precisely which earlier reduction removed it, nor that fixing the belief would win the game. Evidence: [private metrics](../results/sketch5-adaptive-time-screen-2026-10-27/matches/screen-81501-white/game/81501-white-metrics.jsonl).

Past recovery work must inform the next design:

- [Restart recovery](../results/sketch5-support-recovery-2026-10-26/analysis.json) recovered none of three naturally depleted cases in its eight-history diagnostic. Replaying from a checkpoint repeatedly did not finish within the bounded work.
- [Incremental recovery](../results/sketch5-incremental-recovery-2026-10-26/complete-analysis.json) preserved progress across calls but still materialized whole intermediate successor sets. Its normal-clock screen had zero recoveries, five games blocked by capacity and one invalid game without a checkpoint; it scored 13/24. The proposal must address that capacity bottleneck, not merely rename this attempt.
- [Auxiliary recovery](../results/sketch5-aux-recovery-2026-10-27/completion-review.json) achieved seven natural recoveries and resumed search, but scored 13.5/24 and failed the advancement rule. Recoverability can work without yet establishing superior strength.

## Proposed next investigation

First perform a causal tracking audit, then implement one bounded hypothesis if that audit supports it. This outline is not an execution protocol and assigns no new seeds or launch permissions.

1. Record the exact parent pool, operation cursor, RNG state and retained indices immediately before each main reduction. Record the generated successors and reason for any later invalidation. Use existing inspected losses only as development examples.
2. On Sketch5, replay only private observations and actual own moves. Compare the existing tracker with an exact reference where feasible. Give the reference an explicit diagnostic resource limit; exceeding it means inconclusive, not that no compatible state exists.
3. Join referee truth only after inference. Locate the first lost real position both as a full native state and as a board/rights/phase projection, so differences in counters or repetition representation are not mistaken for piece-placement loss. Record whether the loss came from pruning, an update error, or a time/capacity interruption.
4. Prototype a deferred frontier: preserve unprocessed parent states and resumable child cursors, with a shared private-event journal. Stream descendants through subsequent observations rather than materializing every intermediate generation before continuing. Publish only individually complete current-history descendants. Keep unexplored work separate from current support.
5. Test under the same total turn allowance and memory limit as the parent candidate, charging all belief/archive/search work. Keep evaluator, opponent model and search-root ceiling unchanged. Prefer no off-turn computation. Explicitly log archive overflow, backlog age, first usable descendant time, private-history validity, recovered searches and fallback streaks. Archive overflow must never masquerade as exhaustive coverage.
6. Freeze engineering choices before a held-out diagnostic; exclude development seed families. Require exact small-case parity, deadline-resumption integrity and meaningful recovery under matched budgets before safety games. Predeclare the quantitative efficacy gate and resource ceilings in a separate protocol. Then use fresh 24-game balanced-color screens and the established 15-point/zero-forfeit advancement standard. Confirmation and replication remain separate.

A fair comparison must distinguish complete exact tracking from a complete current-history subset with unresolved backlog. Both can offer valid search boards, but only the first certifies that every compatible possibility is represented explicitly at that moment. A nonempty subset can still miss the real position.

Full compact constraint tracking, inspired by Darkboard, is a larger second direction. Independently storing possible locations for pieces loses cross-piece and historical correlations; it can guide conservative threat reasoning, but cannot be treated as a calibrated posterior or fed into search as if every generated board were history-consistent. Information-gathering rewards and likelihood-guided ordering should likewise remain separate experiments.
