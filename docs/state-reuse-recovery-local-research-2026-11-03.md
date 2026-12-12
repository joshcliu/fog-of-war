# Exact state reuse in recovery — November 3, 2026

The candidate passed correctness and duplicate-work checks but **failed its
recovery usefulness gate**. All three arms restored support on 1 of 24 empty-main
decisions. This is a completed local mechanism study, not a playing-strength
result. No default, frozen bot or remote worker changed.

## Hypothesis and implementation

The [preceding reachability study](reachability-recovery-local-research-2026-11-03.md)
showed strict DFS spending millions of transitions on an unproductive checkpoint.
Source inspection suggested duplicate work: different hidden move sequences can
reach the same complete board at the same private-history endpoint. Existing
bounded recovery merges pending duplicates; strict DFS did not.

The isolated candidate stores up to 8192 exact `(endpoint, PackedPos)` keys.
`PackedPos` includes every piece, side to move, castling rights, en passant and
move counters. Hash collisions are resolved by full-key equality. A repeated
fresh frame can share its earlier representative's traversal obligation because
strict DFS retains every unfinished continuation and every completed output.
Resuming a partially explored frame is not treated as a duplicate.

The table uses FIFO eviction: forgetting a key can repeat work but cannot discard
a possible board. Appending a private event clears the cache; former outputs are
requeued for the new suffix as before. No incomplete subtree is labeled exhausted.
This is reuse of exact states, not merging approximately similar boards or
assigning probabilities. Reachability pruning is disabled in the comparison.

Modes are disabled (default), observe duplicates without skipping, and reuse.
The production module remains untouched. The isolated build passed the original
DFS and reachability regressions plus 31 new full-set cases. Default-off and
observation-only fixed-step behavior matched the prior module. Tests cover
single-step interruption, new evidence, one-entry cache eviction, castling,
en passant, promotion, zero-time no-ops and preserving a continuation on an
explicit capacity failure. A small commuting-move example reduced transitions
from 166 to 138 with the same 48 possible boards.

## Diagnostic failures and corrected measurement

Both failed attempts remain preserved:

1. Probe V1 stopped before search. JSON turned the move tuple into a list that
   the native API rejected. V2 converted that container explicitly, preserving
   the private-ledger digest, candidate binary and limits, with fresh seeds.
2. V2 completed but failed the duplicate gate: all five newest checkpoints
   exhausted without a witness in 4–41,690 primitive steps and had no duplicate
   hits. That measured the quick rejection stage, not the expensive recovery
   traversal already observed in full traces. No candidate comparison launched
   from that failed gate.

V3 separately registered the full newest-to-oldest checkpoint traversal, using
all five cases and a shared four-million-step cap per case. It advances to an
older checkpoint only after the current one completely exhausts with no output.
It changes measurement scope, not the candidate, cache capacity or >=10% duplicate
threshold in two histories. All seeds were fresh; no case was replaced.

| Frozen private history | Repeated lookups | Last examined checkpoint | Primitive steps |
| --- | ---: | ---: | ---: |
| 1642106 Black | 51.83% | 9 | 4,000,000 |
| 1642107 Black | 48.82% | 21 | 4,000,000 |
| 1642109 Black | 0.95% | 13 | 2,125 |
| 1652106 White | 54.91% | 16 | 4,000,000 |
| 1653106 Black | 70.09% | 29 | 4,000,000 |

That gate passed. The table reports repeat hits in an 8192-entry cache, not the
fraction of all transitions that can be removed. Eviction misses older repeats;
a repeated subproblem can have many transitions beneath it. The easy history
stopped after finding 32 current witnesses. All inputs were player-private.

## Complete matched recovery result

The next protocol used the same five sealed fixtures as the preceding study,
fresh recovery seeds common across arms, and rotating arm order. Main beliefs
were not regenerated. Recovery had the same one-second/20% allowance, measured
main/archive costs, one-second search reserve, 8192 continuation/output capacity,
32-world target and eight-call limit before a first witness.

| Private history | Empty decisions | Bounded replay | DFS, reuse off | DFS, reuse on |
| --- | ---: | ---: | ---: | ---: |
| 1642106 Black | 8 | 0 | 0 | 0 |
| 1642107 Black | 2 | 0 | 0 | 0 |
| 1642109 Black | 1 | 1 | 1 | 1 |
| 1652106 White | 5 | 0 | 0 | 0 |
| 1653106 Black | 8 | 0 | 0 | 0 |
| **Total** | **24** | **1** | **1** | **1** |

The registered gate required recovery in at least two histories, more restored
decisions than disabled DFS, at least as many as bounded replay, a resumed
recovery, meaningful reuse and clean integrity/timing checks. Efficacy failed.
Every attempt and case was retained. No strength games are authorized by this
result, and no additional cache sizes were tried.

Reuse did change traversal. In 1642106 Black, it exhausted checkpoint 9 and
reached checkpoint 5 while ordinary DFS remained at 9. That still produced no
current witness. In 1653106 Black it skipped 3,835,865 repeated subproblems, but
both strict variants remained at checkpoint 29 through ply 59. More efficient
traversal did not overcome the remaining distinct search space within the cap.

## An additional sensitivity finding

Bounded recovery restored 7/24 decisions in the preceding reachability study
and 1/24 here. The frozen private histories, checkpoint pools and main costs were
identical; recovery seeds were fresh. Its deterministic seeded hash ranking
changes which pending branches survive its finite capacity. Timing can also
affect bounded progress, so this two-run comparison cannot isolate the seed's
entire causal effect or estimate a success probability. It demonstrates that the
earlier six-turn rescue in 1653106 Black did not replicate under this registered
configuration. Those earlier turns must not be selected or pooled as proof of
reliable recovery.

Strict DFS uses a different, weak hash-XOR root ordering. Nearby seeds need not
produce substantially different root permutations. The off/on comparison shared
the exact same ordering; the runs are not independent DFS ordering trials.

## Integrity, resources and scope

All 128 sampled returned boards passed the private observation and legal-action
checks. Current-prefix certificates, full sets when comparable, source snapshots,
native/build hashes and resource checks passed. Maximum recovery-cap overrun was
1.005 ms, below the registered 80 ms tolerance. The completed build/checks used
19.62 child-process seconds, corrected fixed-work measurement 4.58 seconds, and
matched recovery 58.46 seconds. Peak observed RSS was 611 MB during build and
63 MB during matched replay. These are sampled process-tree peaks, not exact
allocation high-water marks.

All execution was local, sequential, nice 10, under the compute lock and 6 GiB
watchdog. All child handles terminated and the slot was released. Recorded moves
and clocks are held fixed, and search is reserved rather than executed. Parsing,
certification and validation costs are outside the simulated per-turn sum.
These are neither full-controller timing checks nor 24 independent games.

At 21:55 UTC Sketch5 had no live research worker. Load 518.65 and CPU pressure
45.01% still exceeded the unchanged 192/10% limits. No remote evaluation ran.
The goal of fresh >=18/24 Linux results against the incumbent and other strong
stored bots remains unproved. Both automations remain paused.

## Research decision

Do not integrate exact state reuse by itself. The implementation demonstrates
safe savings, but not a useful recovery improvement under the actual allowance.
Reachability pruning, checkpoint scheduling and exact state reuse have now each
failed a usefulness test; another replay speedup needs stronger justification.

The next analysis should quantify which emergency decisions need full hidden
boards and which can use the private facts already retained. Review the older
auxiliary/compact mechanisms and their failed cases before proposing one bounded
approximate reconstruction or emergency-policy hypothesis. Any synthetic board
must be labeled approximate, satisfy current private facts, preserve important
threat alternatives and never be presented as a full-history witness. The already
prepared Linux emergency-policy/guard evaluation remains pending unchanged host
availability; no local diagnostic substitutes for that strength evidence.

## Evidence

- [Implementation](../benchmarks/misty_state_reuse/README.md).
- [Preflight protocol](../benchmarks/plans/macos-misty-state-reuse-preflight-2026-11-03-v1.json)
  and [passed checks](../results/macos-misty-state-reuse-preflight-2026-11-03-v1/gate.json).
- [V1 reader failure](../results/misty-state-reuse-review-2026-11-03/probe-v1-failure.json)
  and [V2 measurement failure](../results/misty-state-reuse-review-2026-11-03/probe-v2-scope-failure.json).
- [Corrected measurement protocol](../benchmarks/plans/macos-misty-state-reuse-probe-2026-11-03-v3.json)
  and [duplicate-work gate](../results/macos-misty-state-reuse-probe-2026-11-03-v3/gate.json).
- [Matched protocol](../benchmarks/plans/macos-misty-state-reuse-replay-2026-11-03-v1.json)
  and [failed efficacy gate](../results/macos-misty-state-reuse-replay-2026-11-03-v1/gate.json).
- [Completion audit](../results/misty-state-reuse-review-2026-11-03/completion.json).
