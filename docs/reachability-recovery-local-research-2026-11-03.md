# Frozen failure fixtures and reachability pruning — November 3, 2026

The candidate is correct on the registered checks but **failed its recovery
usefulness gate**. In five naturally depleted private histories, a necessary
reachability filter restored support on 1 of 24 empty-main decisions, identical
to strict DFS without the filter. Existing bounded recovery restored 7 of 24.
No candidate was installed and no strength games ran.

## Why freeze the failures first?

The preceding [DFS studies](dfs-recovery-local-research-2026-11-03.md) regenerated
the main finite belief for each batch. New seeds and deadline variation changed
which histories depleted, obscuring recovery comparisons. This study first ran
the main tracker once and sealed its private events, checkpoint boards, empty
flags, clocks and measured component costs. All recovery arms then received
identical inputs. Main tracking was never rerun during the comparison.

The preregistered capture selected 15 historical histories with emergency use.
Five depleted naturally during their fixed windows, producing 24 empty-main
decisions. Ten did not deplete and remain in the manifest; none was replaced.
The capture did not force emptiness. Fresh algorithm seeds do not make previously
reviewed source games independent validation data.

The fixtures contain delivered private observations, recorded own moves,
checkpoint subsets and certificates. They contain no referee boards or hidden
opponent moves. The driver holds the complete historical fixture but supplies
only the current prefix to recovery. Main costs and recorded moves are fixed,
so this is a reconstruction diagnostic, not counterfactual play or a full
controller clock test.

## Candidate and correctness checks

An old checkpoint can be inconsistent with a later observation even before we
enumerate every intervening opponent move. For example, an enemy knight on b8
cannot become a visible knight on f6 in one opponent move. The new opt-in Rust
filter checks this necessary condition before expanding a reconstruction node.

The movement graph is deliberately permissive: it ignores blockers, allows
waiting, includes pawn promotion and relaxed castling, and permits different
observed pieces to share the same hypothetical ancestor. Each observed enemy
piece must have at least one ancestor that can reach its square within the
known number of opponent moves. It uses at most four opponent moves and only
observations already delivered to the player. Passing does not prove consistency;
failing proves impossibility under these relaxed movement rules.

The isolated native build passed the original DFS regressions and 31 exact small
history comparisons, including castling, en passant and promotion for both sides.
Enabled, disabled and single-step enumeration returned identical exhaustive
sets. Additional checks cover zero-duration no-ops and adding observations while
ancestors are suspended. In the knight example, the filter reduced transitions
from 11 to 5 without changing the output set. The production native module and
all defaults remain unchanged.

## Complete matched comparison

All arms used the same frozen checkpoint sets, current private prefix and
per-turn recovery allowance, capped at one second and 20% of the adaptive
allowance. Existing main/archive costs and a one-second search reserve were
charged. The native capacity was 8192, target output 32, and an episode stopped
after eight recovery calls before its first witness. Arm order rotated each turn.

| Private history | Empty-main decisions | Existing bounded replay | Strict DFS | DFS + reachability |
| --- | ---: | ---: | ---: | ---: |
| 1642106 Black | 8 | 0 | 0 | 0 |
| 1642107 Black | 2 | 0 | 0 | 0 |
| 1642109 Black | 1 | 1 | 1 | 1 |
| 1652106 White | 5 | 0 | 0 | 0 |
| 1653106 Black | 8 | 6 | 0 | 0 |
| **Total** | **24** | **7** | **1** | **1** |

The registered gate required enabled filtering to recover in at least two
histories, improve on disabled DFS, match or exceed bounded replay, and satisfy
the integrity and timing checks. It failed the efficacy requirements. These are
correlated decisions from five source histories, not 24 independent games.

The mechanism did execute: four histories had substantial pruning. In 1653106
Black it rejected 6,007,941 impossible nodes, but still failed to reach a current
witness from checkpoint 29. Unfiltered DFS examined 30,610,875 transitions by
ply 59; filtered DFS examined 26,763,369. Both remained on the same unproductive
checkpoint. Bounded recovery had moved to checkpoint 21 and returned support
at plies 49, 51, 53, 55, 57 and 59. Faster rejection alone did not resolve the
scheduling and combinatorial bottleneck.

All 449 sampled output boards passed current private visibility and legal-action
checks. Source/input/native hashes matched. Maximum measured recovery overrun
was 0.844 ms, below the registered 80 ms tolerance. The diagnostic's largest
charged component sum was 2.967 seconds. This sum excludes parsing, checkpoint
certification and validation, and reserves rather than executes search; it must
not be presented as an end-to-end game latency result.

Capture took 153.15 child-process seconds, build/preflight 19.85, and matched
replay 54.10. Peak observed tree RSS was respectively 251 MB, 610 MB and 59 MB.
Everything ran sequentially under the local compute lock at nice 10 with a
6 GiB watchdog. All jobs completed and released their locks.

## Recovery is not certainty

After inference finished, a separate audit compared sampled outputs with the
referee positions. None of the 449 inspected boards had the exact actual piece
placement. At most 64 boards were inspected per arm/turn, so this does not show
that the larger output pools excluded the actual board. It does show why a
nonempty compatible set must not be treated as a calibrated posterior.

In 1642109 Black at ply 19, the actual hidden white king was on g1; none of the
sampled boards from any arm placed it there. In 1653106 Black the actual white
king was on h1. Bounded recovery's inspected pools included h1 in 2/64, 1/64,
1/64 and 2/64 boards at plies 51–57, but its final single board at ply 59 placed
the king on g1. These are post-decision coverage observations, not new weights,
training labels or inputs to recovery. They provide no evidence of better play.

## Next hypothesis and limits

Source inspection identifies a concrete difference worth measuring: bounded
replay merges identical pending full states at the same private-history endpoint.
Strict DFS can reach that same subproblem through multiple hidden move orders
and repeat its work. Duplicate frequency has not yet been measured, so it is
only a plausible explanation.

A next bounded diagnostic should measure exact repeated subproblems and test
safe memoization/merging, with cache eviction affecting reuse only and never
discarding a live continuation. Incomplete work must never be labeled exhausted.
Any new experiment needs its own protocol, seeds and full-set interruption
checks. These already-inspected fixtures can guide development; later held-out
private histories and fresh Linux games are still required.

The DFS root-order function uses a hash XOR seed, which does not promise strong
permutation changes for nearby seeds. Enabled and disabled arms shared the exact
same order, making their comparison valid, but seed changes should not be
described as independent DFS order trials. Changing ordering is a separate
hypothesis, not an unrecorded fix to this completed study.

At 21:32 UTC Sketch5 had no live research workers, but load 613.72 and CPU
pressure 53.68% exceeded the unchanged admission limits of 192 and 10%.
No remote build or strength evaluation was launched. The active >=18/24
multi-opponent goal remains unfulfilled; local mechanism results do not replace it.
Both automations and the original shortened confirmation remain stopped.

## Evidence

- [Capture protocol](../benchmarks/plans/macos-misty-failure-fixtures-2026-11-03-v1.json)
  and [complete capture manifest](../results/macos-misty-failure-fixtures-2026-11-03-v1/manifest.json).
- [Preflight protocol](../benchmarks/plans/macos-misty-reachability-preflight-2026-11-03-v1.json)
  and [passed gate](../results/macos-misty-reachability-preflight-2026-11-03-v1/gate.json).
- [Matched protocol](../benchmarks/plans/macos-misty-reachability-replay-2026-11-03-v1.json)
  and [failed efficacy gate](../results/macos-misty-reachability-replay-2026-11-03-v1/gate.json).
- [Completion/provenance audit](../results/misty-reachability-review-2026-11-03/completion.json),
  [post-decision king coverage](../results/misty-reachability-review-2026-11-03/king-coverage-postaudit.json),
  and [remote capacity snapshot](../results/misty-reachability-review-2026-11-03/resources-before.json).
- [Isolated implementation](../benchmarks/misty_reachability/README.md).
