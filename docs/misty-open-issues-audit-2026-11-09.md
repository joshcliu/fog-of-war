# Misty open-issue audit and next combination

Read all 16 open issues and the two available issue discussions on November 9,
2026 UTC. Nine concern playing strength; seven concern packaging, interfaces or
another game. We had investigated many of the strength themes, but that is not
the same as implementing and testing each issue's specific proposal.

The public source snapshot is
`results/misty-issue-audit-2026-11-09/public-issues.json`. The inventory below
separates upstream claims from evidence in this repository. Upstream scores are
not our scores. None of this review promotes a bot or authorizes an upload.

Current continuation: A completed its eight safety games (3/4 short-clock,
0.5/4 normal-clock; zero forfeits). B and A+B passed all 42 integration processes
and independent inspection. Their first safety harness stopped before games on
a historical-fixture endpoint mismatch; that failure is preserved. Separate V2
corrects only fixture handling, keeps real-game checks and candidates unchanged,
and uses fresh seeds for eight safety games per arm. Earlier design paragraphs
below are dated history; `docs/research-status.md` and coordinator hold current
execution state. No completed strength screen exists for these new variants.

At the 05:28 UTC check, both B and A+B had completed their four short-clock
safety games at 3/4, without forfeits; B's first normal-clock game was a loss.
The remaining normal-clock games continue unchanged. The
[private-game review](misty-issue-safety-private-review-2026-11-09.md) separates
unfinished belief updates from searched risk/value errors. The full three-arm
strength screen has prepared source but is not registered or running yet.

## Strength issues

| Issue | What we already did | Remaining proposal and disposition |
| --- | --- | --- |
| [#5: stalled expansion](https://github.com/brianhliou/misty/issues/5) | Soft selection and continued refinement restored tree growth in fixed-work tests. The Linux V3 safety run stopped after six games on an incumbent startup failure; it produced no normal-clock screen. Other larger/deeper variants have separate negative results. | The author's specific combination of soft selection with about **100 expansions**, rather than 2,000, has no clean equivalent test here. Prioritize this bounded variant. |
| [#6: expensive CFR traversal](https://github.com/brianhliou/misty/issues/6) | Corrected opponent-reach weighting and immutable-per-iteration regret aggregation. Our corrected traversal still visits every child. | **Partial pruning**, not simply restricting CFR to the expansion scope, is the paper-supported direction. Instrument visited nodes and develop a separate correctness oracle before combining it. |
| [#7: time allocation](https://github.com/brianhliou/misty/issues/7) | Whole-turn budgeting, deadline continuation, idle-budget belief work and adaptive timing already exist. The isolated 2/4/6-second Linux timing screens scored **9.5, 13.5 and 13/24**, respectively. | Do not blindly increase time or re-enable those failed variants. The latest extra-650-ms belief-reserve diagnostic had 500 decisions per arm, two emergencies each and no rescues. |
| [#8: convergence](https://github.com/brianhliou/misty/issues/8) | Completed-policy checkpoints and continued refinement exist. A separate objective diagnostic examined 15 searched endpoints, but was not a Nash-gap or convergence guarantee. | Record root-policy movement and solve/expansion work. Treat L1 policy stability as a diagnostic, not proof of equilibrium; test an early-stop rule separately. |
| [#9: endgame conversion](https://github.com/brianhliou/misty/issues/9) | A private-history repetition diagnostic checked 19 contracts and 1,089 queries; it remained passive. We have also investigated guard overrides. | A bare-king progress evaluator plus appropriately qualified commit behavior is not validated. Keep it a separate endgame candidate: avoiding every repetition or suppressing every guard is unsound. |
| [#10: lost belief support](https://github.com/brianhliou/misty/issues/10) | Implemented/tested several checkpoint, deferred-update, incremental replay, auxiliary-support and bounded-cursor approaches. Fog-specific en-passant correctness is repaired. Many recovery studies failed their gates. | Fresh-independent-seed replay of the **entire** private history is not interchangeable with our checkpoint/backlog experiments. It remains a distinct candidate, with strict current-endpoint validation and bounded retries. |
| [#11: Obscuro parity](https://github.com/brianhliou/misty/issues/11) | All-game resolving was tested; the historical Linux screen scored 18.5/24. We have tried root reuse, compact blueprints and larger search. Root reuse scored 9.5/24 in its separate Mac screen. | Reusing root worlds is not faithful tree/regret carryover with reach-weighted gifts and safe Maxmargin. That architecture, and shared-tree solver/expansion threading, remain substantial separate projects. |
| [#16: shallow tactical values](https://github.com/brianhliou/misty/issues/16) | Tested broader depth/search changes and opponent-capture expansion. One capture-expansion diagnostic activated without changing final decisions. | The specific **depth-4 refresh of overlooked captures alongside leading alternatives** is not those earlier tests. Prioritize a bounded, atomic refresh followed by re-solving, with unchanged Stockfish binary. |
| [#17: equal hidden-history weights](https://github.com/brianhliou/misty/issues/17) | A fixed observation prior improved predictive log loss about 16%, but failed its coverage gate. An advisory pilot produced nonuniform forecasts without proving stronger play; later capture/quiet slices differed. | Full trajectory-likelihood weighting is not validated or deployed. Better move prediction alone does not justify posterior weights. Retain support and test calibration/coverage before a separate policy change. |

### Important correction to #6

Read the [author's follow-up](https://github.com/brianhliou/misty/issues/6#issuecomment-5902169895),
not only the original issue body. It corrects the earlier bounded-subgame explanation:
[Obscuro Appendix C.6](https://arxiv.org/html/2506.01242v2) names partial pruning
as a way to reduce CFR traversal cost. KLUSS controls a different operation.

Our `benchmarks/misty_counterfactual_repair/reach.rs.inc` recursively traverses
all children. It simultaneously computes both players' regret contributions and
updates unweighted action-visit/value moments used by expansion. Dropping a
zero-probability action is not generally safe: its counterfactual value can still
be needed for regret at an ancestor. Even a valid regret-pruning condition may
alter these auxiliary statistics. A patch needs explicit semantics for both,
tests on shared information sets, and a comparison to an unpruned oracle.
Regret-based pruning and ordinary partial pruning are also not interchangeable;
we should not insert a negative-regret rule into clipped predictive CFR+ casually.

### Important distinction for #10

Upstream discusses an exact compatible set up to a 16-million-board cap. Our
serving controller has separately bounded current support and pending work, plus
cooperative deadlines. An empty current output while enumeration is unfinished
does **not** certify that the retained history is contradictory. Increasing the
cap, speeding up the queue, continuing unfinished enumeration, replaying from a
checkpoint, and rebuilding from the initial history solve different problems.
The current queue shortcut preserves the retained set; it does not recover
discarded paths or implement the fresh-seed reconstruction proposal.

## Non-strength issues

| Issue | Relevance to this project |
| --- | --- |
| [#1: binary wheels](https://github.com/brianhliou/misty/issues/1) | We already require and freeze the Rust extension for qualified Linux runs. Building upstream distribution wheels is a packaging project, not a missing acceleration flag in our tested bot. |
| [#3: core/PyO3/WASM split](https://github.com/brianhliou/misty/issues/3) | Potential browser-analysis tooling; not implemented and not needed to test playing strength. |
| [#4: fog xiangqi](https://github.com/brianhliou/misty/issues/4) | A different game; outside the chess objective. |
| [#12: minimal JSON engine](https://github.com/brianhliou/misty/issues/12) | Our MIT-wire adapters and simple opponent baselines serve local testing. That does not claim implementation of the upstream example protocol. |
| [#13: PGN export](https://github.com/brianhliou/misty/issues/13) | We have game JSON and a replay viewer. Upstream self-play PGN export is a separate interface task, not a strength feature. |
| [#14: terminal play](https://github.com/brianhliou/misty/issues/14) | Local browser human play already serves the user's play-against-bot use case; it is not the proposed upstream terminal command. |
| [#15: Python-version matrix](https://github.com/brianhliou/misty/issues/15) | Our runtime is pinned and tested. We have not qualified every advertised Python version; do not claim that matrix passes. |

## Next research package: controlled growth plus tactical refresh

This is a **design, not a registered or launched experiment**. A machine-readable
design lives at `benchmarks/plans/misty-issue-combination-2026-11-09-design.json`.
The active queue-admission worker owns the remote source/compute locks. Its
sources and original gates must finish unchanged. This audit does not queue a
duplicate job or silently add features to it.

Use the frozen combined-correctness/Idle-Budget Linux parent with the en-passant
repair. Freeze its exact release, adapter, runtime, native library and Stockfish
before registration. Do not add failed reserve, root-reuse, timing or likelihood
variants, or the unvalidated queue optimization. Keep the current root count,
belief caps, tree-memory cap, clock formula and final commit reserve fixed.

1. **A: controlled growth.** Enable soft selection only when the restricted walk
   has no expandable leaf. Cap successful expansion events at 100 per turn;
   retain the existing time and node ceilings. After that cap, continue solving
   the completed tree. Count successful expansions, evaluated leaves, empty
   selections, solver iterations, and time in each phase separately. One
   expansion may produce many evaluated children; these counts are not synonyms.
2. **B: tactical refresh.** Re-evaluate leading alternatives and overlooked legal
   captures using depth 4, then let the information-set solver revise its policy.
   Use only existing private search roots; never choose the most favorable board.
   A root action must be evaluated over the same complete weighted root batch
   as its comparators. Keep a separate cache namespace for depth/settings and
   apply a whole completed refresh batch atomically. If the deadline interrupts
   a batch, retain the prior completed policy. No partial-board mean and no
   direct Stockfish overwrite of a fog policy.
3. **Passive measurements from #8.** Record root-policy movement at existing
   checkpoints and phase costs. This first package changes no early-stop rule.
   Completed checkpoints and existing final tactical/legality checks remain.

The exact bounded B work rule and solver insertion point still require source
review and contracts; they must be frozen **before** outcome-bearing tests.
In particular, refreshing an already expanded subtree is different from replacing
an unexpanded leaf. The implementation must specify which values are changed and
ensure all comparison utilities use the same convention. No screen can run while
this is unresolved.

The first A source overlay is prepared in
`benchmarks/misty_issue_combination/controlled_growth.py`, but has **not** been
compiled, imported into a playing engine, functionally tested or uploaded.
It pins the two extracted parent Python files, adds a default-off node-ceiling
growth check, and configures soft selection and the existing per-engine expansion
budget. The 100 cap includes root bootstrap: with 32 roots it leaves at most
68 later successful expansions. Python syntax inspection is not a preflight pass.
Adapter/reset contracts and remote validation remain required.

Preflight must include default-off parity; deadline interruption and cache-depth
tests; small-belief starvation fixtures; synthetic tactic controls; the public
#16 history as development-only evidence; and prospectively frozen held-out
private histories. Report the proportion of complete tactical batches and any
loss of solver iterations or increase in emergencies. Referee truth is used only
after decisions to audit a hypothesis, never as a bot input.

After preflight, use **parent, A, B, A+B**. Each eligible candidate gets its own
eight short-clock safety games and 24 balanced-color normal-clock games against
the same frozen parent, with matched schedules, fresh preregistered seeds and
identical 180+2 clocks. Finish all eligible screens before selection. Keep one
candidate at most: at least 15/24, no forfeits on either side, clean clocks and
provenance. Do not infer complementarity from a few changed moves: compare A+B
with both ablations and record uncertainty.

The screen is not the user's broader goal. Fresh frozen-incumbent and five-roster
opponent checks, and separately registered confirmation/replication, remain
required before claiming general improvement or proposing a default. A failed
combination stays failed; do not retrospectively select a different expansion
limit, refresh budget, seed subset or evaluator build.

## Repository evidence reviewed

- `docs/misty-selection-stalls-review-2026-11-02.md`
- `docs/misty-soft-selection-v2-2026-11-02.md` and coordinator `mistySoftSelectionV3Study`
- `docs/misty-kluss-semantics-2026-11-02.md`
- `docs/deep-refinement-2026-11-04.md`
- `docs/misty-timing-results-2026-11-04.md`
- `docs/misty-counterfactual-reach-results-2026-11-04.md`
- `docs/misty-known-repetition-2026-11-04.md`
- `docs/misty-root-reuse-2026-11-04.md`
- `docs/observation-prior-2026-11-03.md`
- `docs/likelihood-shadow-2026-11-04.md`
- `results/sketch5-elastic-reserve-2026-11-08-v1/closed-inspection.json`

This mapping is not a claim that every historical failure has the same cause.
Mechanism failures, startup failures, Mac screens, Linux screens and arena losses
remain distinct evidence.

## November 9 continuation: arm A preflight dispatched

`sketch5-controlled-growth-2026-11-09-v1` is the separate registered diagnostic
for A, with 483 source/input pins. The combination design above remains
unregistered. The new adapter applies the per-engine settings after constructing
the unchanged combined release and mirrors them on the strategy so an explicit
reset retains the same arm. The source overlay changes only two Python files;
the native library and Stockfish remain byte-identical to the parent release.

The protocol contains 22 processes: synthetic contracts, four matched
parent/default-off/enabled fixed-work groups, one forced checkpoint interruption,
and four paired whole-controller cases. The fixed cases are correlated private
histories from one previously studied game, so they establish mechanics only.
The whole-controller cases explicitly re-root from historical private samples;
they cannot substitute for ordinary-history safety or strength games.

The worker was verified live as PID 1432612, started at 03:25:43 UTC. Its first
four processes passed: contracts and the initial-position three-arm group.
Parent/default-off produced identical fingerprints and checkpoint policies.
The enabled arm expanded 100 times to 2,603 nodes; parent/off expanded five times
to 129 nodes. All finished 512 solver iterations and chose e2e4. This is partial
mechanism evidence only; the original gate and remaining checks are unchanged.

The independent engine-free auditor is
`benchmarks/misty_issue_combination/closed_review.py`. It was prepared after
dispatch and is not an input to the live worker. It requires every declared
process and checks raw checkpoint sequences and paired evidence before accepting
a completed diagnostic pass.

The preflight subsequently stopped on `fixed-3-off` at 03:31 UTC, after 11 clean
processes. Its completion/interruption assertion failed before the probe saved
the runtime stop reason. Preserve V1 as failed; no games or later stages ran.
Three full matched groups established default-off parity and increased expansion,
but cannot pass an incomplete cohort. A new stop-only diagnostic with fresh
seeds inspects the original and disabled arms without changing their behavior.
It does not rerun the candidate or retroactively change V1's gate.

That stop diagnostic completed four calls and identified the normal parent node
ceiling in both fresh pairs. Original and disabled arms returned identical
checkpoints at 416 and 448 iterations. An independently inspected report is
`results/sketch5-growth-stop-diagnostic-2026-11-09-v1/independent-inspection.json`.
The candidate is unchanged in separately registered V2 validation, with fresh
seeds. Parent/off may stop early only at that exact existing capacity guard and
must still match completely; the candidate must complete all 512 iterations.
Other failures remain disqualifying. V1 remains a failed preflight.

### Additional source constraints for arm B

The frozen Stockfish wrapper caches evaluations under `(board.epd(), perspective)`
without a depth field. Merely changing its lean client's `_leaf_depth` can return
a depth-1 cache entry as if it were a new depth-4 evaluation. The new evaluator
must isolate the cache or include evaluator settings in its key. This is a
prospective integration hazard, not evidence that this bug occurred in deployed
depth-1 play.

The same lean UCI reader retains the last scored line but discards its reported
depth and bound annotations. A `go depth 4` request is not proof that the result
reached depth 4 when a deadline intervenes. Arm B needs explicit achieved-depth
telemetry and an incomplete-batch path. Preserve no-PV/terminal handling, score
perspective and response draining. These source findings justify keeping B
separate from A until its own contracts exist.


## Completed controlled-growth validation and next implementation

The fresh V2 preflight and independent audit passed all 22 processes and 488
pins. The four candidate fixed-work probes completed 512 iterations with
100 expansions; parent expansion counts were 5, 10, 78 and 202. Three controller
fixtures gained refinement throughput, while one fell from 22,304 to 3,424
iterations. All clocks, guards, default-off equality and forced interruption
checks passed. These fixtures are development diagnostics; no game score exists
for this candidate yet.

For issue #16, the first implemented component is an unwired atomic native leaf
transaction. It validates the entire bounded batch before any write, rejects
terminal/expanded/stale nodes, and preserves shared regrets and accumulated
statistics. A separate cache namespace includes depth, full FEN, perspective and
engine settings; requested depth alone is not accepted as an achieved-depth
score. The primitive study is registered and launched with new synthetic seeds.
It does not yet contain an actual UCI request or playing-controller hook.

The proposed integration refreshes only root actions whose corresponding child
is an unexpanded, nonterminal leaf in every existing sampled world. It selects
two highest-policy eligible actions plus up to two overlooked captures. Every
action uses the same complete root set. At most 500 ms or 20% of remaining
search time is allocated, preserving 350 ms for solving. Publication requires
32 additional solver iterations after an atomic update. This narrows the broad
issue suggestion to a bounded hypothesis; it cannot overwrite an expanded
subtree with a shallow value or directly force a capture. These integration
choices remain design, pending real-UCI, cancellation and controller tests.

The primitive study completed all four remote processes; independent review
verified 493 pins, the exact compiled overlay, ten helper contracts, ten
rejected native batches and two unused-API parity cases. Real-UCI and controller
validation remain pending. The UCI helper is prepared but unwired and untested.

The eight-game controlled-growth safety run was dispatched once as
`sketch5-controlled-growth-safety-2026-11-09-v1`, PID 1807282, and verified live
at 04:06:26 UTC. It uses the exact V2 preflight artifacts and no tactical code.
Four 30+0.2 games and four 180+2 games use fresh balanced-color seeds. It cannot
automatically start a screen or change the default. At dispatch there were zero
completed games; consult the coordinator for current counts.
