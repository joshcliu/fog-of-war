# Idle belief budget: completed screen

The opt-in candidate finished both preregistered screens on Sketch5. It passed
the exploratory advancement rule, but did not reach the separate 20/24 goal.
It remains an experimental candidate. The original user-shortened confirmation
stays stopped; no new 100-game run, submission or default change follows.

| Opponent | Points | W/D/L | Paired bootstrap 95% interval |
| --- | ---: | ---: | ---: |
| Frozen Linux Adaptive | 19/24 | 18/2/4 | 66.7–91.7% |
| Frozen all-game-resolving Misty parent | 15/24 | 14/2/8 | 43.8–79.2% |

Both thresholds were 15/24. The parent interval includes 50%, so this screen does
not establish a reproducible gain over the parent. These are separate cohorts,
not pooled with historical results or the Mac incumbent.

All 56 attempts completed: eight safety games and 48 strength games. The worker
exited 0 and was independently verified absent before any subsequent diagnostic.
There were no forfeits, clock/protocol failures, replacement seeds or retries.
All closed replays, ordered attempts, source identities, frozen flags, startup
contracts, memory limits and recorded host-admission checks passed the audit.
The study used sequential games, two physical CPUs and their SMT siblings,
zero GPUs, and the registered 180+2 strength clock.

- [Protocol](../benchmarks/plans/sketch5-misty-idle-budget-games-2026-11-03-v1.json)
- [Full replay audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-status84-complete-review.json)
- [Terminal cohort audit](../results/misty-v1-opponents-review-2026-11-03/idle-budget-terminal-cohort-audit-v1.json)

## What the intervention actually did

The feature spends otherwise unused turn allowance on an existing unfinished
belief update only when there are zero current boards. It stops at the first
current output, completion, or the existing deadline minus the search reserve.
It does not change the native enumerator, board cap, root sample size, evaluator,
game clock, five-second turn ceiling or emergency policy.

Across 2,208 strength decisions, 26 extension calls produced current output seven
times. There were 51 emergency decisions: 18 unfinished-empty and 33
completed-empty. All seven recoveries occurred against the parent. Against the
incumbent, all 19 points came from 23 games with no activation; the remaining
game lost after 12 unsuccessful extension calls. These outcomes do not identify
a causal strength benefit from the feature. Against the parent, the four games
with recoveries scored 1.5/4; selecting difficult states likewise does not
estimate benefit or harm.

The recovery cases expose limits worth preserving in the research record:

- A recovered draw later exhausted all remaining boards and used 28 consecutive
  emergencies: [completed-empty review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-completed-empty-draw-review.json).
- A loss spent 23.78 extra seconds without recovering current support:
  [persistent emergency review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-persistent-emergency-review.json).
- Another loss had a logged compatible frontier with a legal continuation matching
  the next observations, then lost all support. Hash retention can evict recent
  states; the individual eviction has not been instrumented:
  [frontier review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-recovered-frontier-loss-review.json).
- A normal-search loss involved two king-risk guards disagreeing on separate
  samples, with no belief failure:
  [guard review](../results/misty-v1-opponents-review-2026-11-03/idle-budget-disagreeing-king-guards-review.json).

## Next question

After the cohort finished, the independently registered search-semantics
diagnostic ran once and passed. Four abstract fixtures and a 157-node native
tree reproduced the difference between a move-depth filter and forward closure
of a knowledge set. The tested depth-four through depth-six nodes were excluded
by the frozen filter; clearing it made the deep leaf selectable.

This motivates a separate controlled search intervention with identical roots,
time and node limits. It is not evidence that deeper search plays better or a
complete reproduction of Obscuro's subgame construction. Belief retention and
guard disagreement remain separate leads; they should not be bundled into that
comparison. See [the semantic study](misty-kluss-semantics-2026-11-02.md).
