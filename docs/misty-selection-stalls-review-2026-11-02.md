# Leaf-selection stalls — November 2, 2026

The current best completed screen remains 18.5/24. No result below is a game
score or evidence of improved playing strength. The fresh tree-refinement screen
is stopped because its host-admission gate expired before any games.

## Why inspect another search limit?

The seven-ply loss 1402108 White had a complete one-board belief before `d2d4`.
After the opponent's hidden queen move, eight boards were compatible with the
private observation. Every legal move then had nonzero immediate king-capture
risk across those eight boards. The played `c1e3` had the minimum risk, 1/8, but
lost in the actual position. That is a reason to inspect earlier search decisions;
it does not prove a different move or deeper tree would win.

The earlier decision reported 32,256 equilibrium iterations but only 2,042 tree
nodes, well below the 8,192-node cap. The pinned upstream source has a
knowledge-neighborhood filter in native leaf selection: a walk can return no leaf
when its children fall outside the allowed set. This differs from reaching the
memory cap. The full-tree refinement patch cannot help a tree that never fills.

## Diagnostic and an invalid first attempt

The first direct-call probe omitted `kluss_k` and used a different `max_actions`
setting from the production strategy. All its instrumentation pairs matched, but
none exercised the neighborhood filter. Its results are retained as an unscoped
diagnostic and cannot resolve the production hypothesis.

V2 forwards and records the production strategy's search arguments: 32 roots,
`kluss_k=2`, `max_actions=1`, Rust-tree search, and the existing parent profile.
Only its fixed work limit differs: 4,096 iterations without the ordinary per-call
wall deadline, inside a bounded diagnostic watchdog. Both traced and untraced
runs receive only recorded private observations and own moves. There is no
referee-board input. Each pair matched exactly in policy, values, move, roots,
random state, risk counts and belief digest.

| Private-history endpoint | Compatible boards | Final nodes | Null leaf selections | Longest consecutive null streak |
| --- | ---: | ---: | ---: | ---: |
| Initial position | 1 | 129 | 4,092 / 4,096 | 4,088 |
| After `e4 d5` | 1 | 414 | 4,087 / 4,096 | 4,033 |
| After `exd5 Qxd5` | 1 | 3,162 | 4,003 / 4,096 | 1,852 |
| After `d4` and the next private observation | 8 | 7,978 | 194 / 398 | 9 |

The first three cases demonstrate sustained stalls below capacity. The fourth
reached the capacity guard and continued policy refinement. These are selected
development contexts from one game; they are not independent validation cases.
The direct probe excludes strategy pre/post-move hooks, so its move need not be
the exact move a live game would produce.

## Controlled next step

The separately registered soft-selection diagnostic toggles only the existing
upstream `engine._kluss_soft` option. It first uses the ordinary restricted walk.
Only when that returns no leaf does it clear the filter and try one unrestricted
walk. The tree ceiling, native binary, evaluator, root sampler and other flags
remain fixed. A default-off comparison must match the existing probe exactly.

Nine fixed-work runs use four fresh paired seeds. The mechanism criterion is
restored expansion in all three preregistered singleton contexts, with equal
private beliefs, roots and risk-count inputs. No strength games are authorized by
this diagnostic. More expansion can dilute equilibrium work or explore inaccurate
leaf values, so fresh private-history timing checks and games remain necessary.

The intervention completed and passed its mechanism criterion. Independent
saved-output checks verified all nine executions, default-off identity, matched
search inputs and the fixed iteration/memory/tree limits:

| Endpoint | Control nodes | Soft-neighborhood nodes | Control expansions | Soft expansions |
| --- | ---: | ---: | ---: | ---: |
| 0 | 129 | 7,938 | 5 | 279 |
| 2 | 414 | 7,939 | 10 | 233 |
| 4 | 1,554 | 7,956 | 43 | 209 |
| 6 | 7,940 | 7,948 | 211 | 210 |

These use fresh diagnostic seeds, so the control values differ from the earlier
table. All three singleton contexts gained expansions; the eight-world context
did not. At endpoint 4 the choice changed from `d2d4` to `b1c3`, and at endpoint 6
from `f1e2` to `c1e3`. Neither change has been shown to improve the game outcome.
The independent review is
`results/misty-tree-refinement-review-2026-11-02/soft-selection-v1-review.json`.

The job is terminal, with no games launched. The next prerequisite is a separately
registered opt-in adapter and fresh held-out private-history timing, default-off
and deadline tests. Shared-host availability still prevents a clean timed cohort:
the last read-only sample at 10:57 UTC reported 8.6–13.8% idle time on the allocated
CPUs and about 48% system CPU pressure. No old stage will be silently rerun.

## Evidence

- Source: `benchmarks/misty_bridge/upstream-5ba2c31.tar.gz`, revision
  `5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`.
- Preserved invalid probe: `results/sketch5-misty-selection-diagnostic-2026-11-02-v1/`.
- Corrected diagnostic: `results/sketch5-misty-selection-diagnostic-2026-11-02-v2/`.
- Independent saved-output review:
  `results/misty-tree-refinement-review-2026-11-02/selection-v2-review.json`.
- Intervention protocol:
  `benchmarks/plans/sketch5-misty-soft-selection-diagnostic-2026-11-02-v1.json`.
- Live job identity: `sketch5-misty-soft-selection-diagnostic-v1`;
  always verify its process before acting on the saved state.

## Adapter preflight and validation correction

The opt-in adapter passed two default-off pairs, two forced deadline cases, and
three real CLI turns. V1 then stopped in its first control history after seven
decisions: at ply 13 the optional material check was cancelled after 0.127 seconds.
The unchanged controller returned its input move, completed the independent
king-risk scan, and used 4.980 of its 5-second budget. No candidate private-history
tests ran. The failed stage is preserved, not reclassified as a pass.

Code inspection shows the frozen runtime deliberately cancels optional material
and catastrophe checks atomically, retaining the input action and restoring RNG.
The older 18.5/24 cohort recorded 292 decisions with an incomplete optional guard
and no incomplete independent king scans on searched moves. These observations
do not establish the cancelled check would have approved the move.

V2 tests that actual contract with controlled mid-guard and post-result failures,
then repeats default-off/deadline/wire checks with fresh seeds. Four different
private histories (1402102 and 1402109, both colors) provide fresh paired checks.
The required independent king scan must complete and match the published action;
optional cancellations must retain their input. Clock, legal-action, memory,
provenance and no-extra-emergency gates remain. No bot code, binary or deadline
changed, and no games are automatically authorized.

V2 completed and passed independent saved-data audit: all five controlled guard
contract assertions, two default-off pairs, two forced deadlines, three actual
CLI turns, and 96 decisions per arm on four unused histories. Both arms had zero
emergencies. Every searched decision had a complete current king-risk table;
all optional cancellations preserved their input action. No budget, memory,
provenance or private-history mismatch was found. Proposed moves differed on
49/96 decisions. That is not a strength result.

A separate fresh cohort is registered as `sketch5-misty-soft-selection-games-v1`: four
incumbent startup margin checks, eight 30+0.5 safety games, then 24 180+2 screen
games. It uses both tree refinement and soft selection on the all-game-resolving
parent; this comparison does not isolate either feature individually. The 11:45 UTC
host sample showed much lower global pressure, but allocated cores still failed
the 80% idle requirement. One bounded admission wait is authorized with unchanged
thresholds; no game starts until the full rule passes. Earlier failed cohorts
remain stopped. Score, forfeits, clocks, private inputs, hashes and host admission
will all be audited before any 20/24 claim.
