# Larger search trees: mechanism passed, short-clock safety failed

The 32,768-node candidate explores a larger, deeper tree within the same turn
budget. It has **not** demonstrated stronger play and failed its first wire
safety game: the mandatory final king-risk scan lacked time to start. The frozen
parent exhibited the same scheduling flaw. No further games were launched.

## Candidate and controlled comparison

The [configuration](../benchmarks/misty_tree_capacity/configuration.py) changes
only the node ceiling from 8,192 to 32,768 on the existing deeper/refinement
composition. Both compositions allow all forward descendants of the same roots
(`kluss_k=None`) and freeze expansion at their cap while continuing equilibrium
updates. The frozen idle-budget parent is the third control. Search roots remain
32, retained capacity 262,144, and the normal turn formula remains capped at five
seconds. Native code, Stockfish, guard logic and the 150 ms maximum reserve are
unchanged. The separate [adapter](../benchmarks/misty_tree_capacity/adapter.py)
requires `--large-tree`; absent the flag it delegates to the original entrypoint.

[Protocol](../benchmarks/plans/macos-misty-tree-capacity-2026-11-04-v1.json),
[probe](../benchmarks/misty_tree_capacity/probe.py),
[runner](../benchmarks/misty_tree_capacity/study.py).
Output: `results/macos-misty-tree-capacity-2026-11-04-v1`.

All 28 scheduled private snapshots from the two completed likelihood-shadow
diagnostic games were included, without selecting on outcome or support size.
Each process replays the observer's private prefix and own actions, verifies the
original history digest, then explicitly re-roots at the saved independent
sample of up to 256 current worlds. This intervention isolates search: it does
not reconstruct the full historical belief or claim a calibrated posterior.
Future observations, the recorded current move and actual opponent moves are
excluded from each decision feature. All arms have identical inputs, RNG state
and root samples; execution order rotates across cases.

The 89 sequential processes passed, including two fixed-work parent/default-off
parity pairs. All 833 source/input pins and 47 overlay files were unchanged.
Peak process-tree RSS was 516,325,376 bytes. The independent terminal review is
`results/misty-tree-capacity-review-2026-11-04-v1/completion.json`.

| Median over 28 contexts | Frozen parent | Deeper/refinement 8K | Deeper/refinement 32K |
| --- | ---: | ---: | ---: |
| Decision time | 0.839 s | 4.980 s | 4.980 s |
| Tree nodes | 7,348.5 | 7,952 | 32,527.5 |
| Completed equilibrium updates | 240 | 33,584 | 7,760 |
| Deepest expanded node | 3 | 7 | 13.5 |
| Decisions with incomplete optional guards | 0 | 16 | 15 |
| Completed independent king scans | 28 | 28 | 28 |

Deepest-node depth is not uniform search depth or Stockfish depth. Every larger
tree exceeded 8,192 nodes, and every 8K composition reached its expansion limit.
The median paired node ratio was 4.09, exceeding the preregistered factor of two.
There were no illegal decisions, deadline overruns, emergency decisions,
evaluator fallbacks/restarts or pending responses in this diagnostic.

The 32K candidate changed 10 moves relative to the 8K composition and six
relative to the parent. Every chosen move had zero immediate king exposure in
the saved support, across all three arms. That metric cannot discriminate their
quality here, and zero sampled exposure is not a guarantee of actual safety.
The 32K variant left material checking incomplete in six cases and catastrophe
checking incomplete in 15; interrupted guards preserved their input. This is
the documented cancellation contract, not completion of all tactical checks.

These results distinguish two bottlenecks: the parent can stop early at its
node limit on larger beliefs, while on small beliefs it may already spend the
full budget repeatedly refining a shallow tree. More nodes do not prove better
decisions. All contexts come from only one paired set of capped games.

## Fresh wire safety failure

A [separate safety protocol](../benchmarks/plans/macos-misty-tree-capacity-safety-2026-11-04-v1.json)
registered four fresh 32-ply games: both colors at 15+0.1 and 180+2. This stage
uses ordinary evolving beliefs and clocks, with no diagnostic re-root or fixed
iteration override. The [runner](../benchmarks/misty_tree_capacity/safety.py)
keeps the existing wire/guard contract and explicitly audits the different node
ceilings for each side. The adapter delegation/missing-overlay checks passed.

The first game, seed 2023101 with candidate White, completed all 32 plies as a
move-limit draw with zero forfeits. Its post-game audit failed. The candidate
omitted the mandatory king-risk scan on all 16 decisions; the parent omitted it
on 15 of 16. Every omission reported `not enough reserve`. No engine restarted
or was killed. The candidate's final pending UCI response is preserved in the
telemetry; pending cancellation is not itself evidence of a fabricated score.
The other three games stayed unplayed. The study remains failed, with all 838
pins unchanged; it will not be rerun under the same seeds or relabelled a pass.

The first White turn makes the defect concrete:

1. Budget: 180 ms; reserve: `min(150 ms, 10% * 180 ms) = 18 ms`.
2. Search deadline: 162 ms. Final deadline: 170 ms, after the separate 10 ms
   output margin.
3. Search returns at approximately 162.2 ms, leaving less than 8 ms.
4. `prepare_king_guard` refuses to start with 12 ms or less remaining, even
   though this starting position contains only one world.

For a fully used search budget A in this range, the remaining time is
`0.1*A - 0.01`, so budgets at or below 220 ms cannot meet the admission check.
This is a shared controller scheduling problem; the larger tree merely makes it
more likely that search consumes its allowance. It is distinct from the optional
late-guard truncation seen in the five-second diagnostic.

Failure evidence and source audit:
`results/misty-tree-capacity-safety-review-2026-11-04-v1/failure.json`.
Raw output: `results/macos-misty-tree-capacity-safety-2026-11-04-v1`.

## Next bounded hypothesis

Test the already implemented early king-risk scan with deeper/refinement search
under the same whole-turn budget. A complete risk table can be computed before
search and bound to current action values afterward. The control also needs
the early scan for an isolated tree-capacity comparison, since the frozen parent
fails this short-clock contract too. This is a justified scheduling composition,
not permission to omit the failing low-clock test or weaken its audit.

That combination needs its own source identities, fresh seeds, composition
checks and wire safety protocol before any strength study. No new combination
is implemented or validated in this report. The earlier composition failure and
this safety failure remain intact. Defaults and remote sources remain unchanged.
The goal of at least 18/24 against every frozen strong opponent is unproven.

At 04:54:11 UTC, the existing Sketch5 cohort/PID 1500034 was verified live:
early 7/11, shield 2.5/10, captor 6/12, with zero reported failures. These are
partial scores against the idle-budget parent, not completed selection evidence.
