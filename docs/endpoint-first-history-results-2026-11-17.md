# Catching up one path restores support, but leaves uncertain beliefs

The 48-filter Sketch5 comparison completed and failed its useful-coverage and
coverage-gain gates. Current support rose from 122/170 to 169/170 queries where
frozen v5 had a native belief. All 47 newly covered queries contained exactly
one projected board. Those forecasts predicted hidden pieces worse than v5's
recorded roots. Frozen v5 is unchanged; this is an inference diagnostic, not a
playing result or admission to games.

The candidate processes the deepest unfinished history while current support
is empty, then returns to global probability-mass priority. Both arms preserve
pending alternatives, probability contributions and enumeration cursors across
deadlines. Their prior, completed-node retirement, measured memory allowance and
private inputs match. The candidate's extra queue and readout costs are charged.

The study used 24 archived frozen-v5 private streams from Wide Refinement seed
pairs 37–48 through ply 64. These were fresh for this inference study, but the
games had already been analyzed: this is development evidence, not untouched
confirmation. Twenty-four disjoint four-logical-CPU lanes ran 48 filters, each
limited to 4 GiB, with a 2 GiB service memory budget and the original 35% turn
allowance. Referee truth and native roots were used only after forecasts sealed.

| Measurement | Global mass priority | Current-endpoint first |
|---|---:|---:|
| Current support on native-live queries | 122/170 | 169/170 |
| Informative support on native-live queries | 102/170 | 101/170 |
| Informative late queries, ply 40+ | 34/77 | 34/77 |
| Fully complete queried posteriors | 97/171 | 94/171 |
| p95 charged time / allowance | 0.969 | 0.965 |
| Maximum process RSS | 1,487 MiB | 1,424 MiB |
| Memory-budget stops | 0 | 0 |
| Total successor transitions | 62.61 million | 59.08 million |

"Informative" means the upper bound on unfinished posterior mass is at most
10%, conditional on the frozen opponent model. It does not guarantee that model
describes the actual opponent. The candidate missed 75% overall informative
coverage, 50% late coverage, and ten-percentage-point improvement over control.
No query newly became informative; seed 659117143 at ply 16 lost that status.

On the 101 informative comparisons, hidden-square Brier error improved from
0.22175 for native v5 to 0.16782; king-location error fell from 0.47794 to
0.30252. The seed-paired 95% interval for hidden-square reduction was
[0.02265, 0.07832]. All 24 streams contributed, including 81 geometrically
hazardous legal actions across ten games. These conditional gains pass the
prediction gate, not the failed availability gates or a strength test. The
action-risk metric does not model terminal wins/draws.

## Why nonempty is not enough

Post-hoc analysis found all 47 newly current queries had one projected board;
nine included the actual piece placement. Their hidden-square Brier error was
0.32111 versus native v5's 0.24048; king-location error was 0.80851 versus
0.66830. Their median unfinished-mass bound was 0.9999999999999207. Normalizing
that tiny completed contribution creates an unjustifiably confident forecast.

For seed 659117138, Black at ply 41, control had no current board and 135,824
pending nodes. Catch-up produced one board while retaining 130,040 pending
nodes. Its completed mass was about 4.10e-10; unfinished mass was bounded by
about 0.06146. Most pending mass remained at depth 34. For seed 659117139,
White at ply 40, the candidate had one current board while most unfinished mass
remained at depth 15. These are unfinished states, not exhaustive contradictions.

The scheduler returns to broad prefix work as soon as one current path exists.
That explains the singleton pattern in these traces. More memory alone does
not solve this: neither arm reached its memory budget. The next design question
is how to keep delivering diverse, history-valid current paths throughout the
deadline, preserving alternatives and accounting for selection bias. A
continuing path-completion service is a hypothesis to specify and qualify,
not an implemented successor or permission to bypass this failed gate.

## Verification and artifacts

Eight projection/metric and eight allocation-denial/resume checks passed.
Independent local artifact/arithmetic audit verified 259 source/input pins,
462 sealed files, three library hashes, disjoint lanes, depth/mass totals,
capacity grants, clocks and score arithmetic. Native inference and referee
scoring ran on Sketch5 under its compute lock; local review did not rerun them.
Operational, memory, mechanism and conditional-prediction gates passed.

Supervisor 1055839 completed at 23:18:48 UTC, exit zero; process absence was
verified at 23:23:10 UTC. No duplicate job, games, default change or upload.

- [Frozen protocol](../benchmarks/plans/sketch5-endpoint-first-histories-2026-11-17-v1.json)
- [Study review](../results/sketch5-endpoint-first-histories-2026-11-17-v1/review.json)
- [Independent audit](../results/local-endpoint-first-history-review-2026-11-17-v1.json)
- [Post-hoc forecast/backlog analysis](../results/local-endpoint-first-history-analysis-2026-11-17-v1.json)
- [Mechanics and default-off parity](endpoint-first-mechanics-2026-11-17.md)
- [Deadline-driven search and limits](deadline-driven-search-2026-11-17.md)
