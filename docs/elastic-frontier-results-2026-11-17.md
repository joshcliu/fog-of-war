# More memory did not resolve more histories

Elastic frontier V2 completed all 48 private-history filters and failed its
coverage/gain gate. Integrity, clock, memory, mechanism and predictive checks
passed. No games, default change or arena upload follow. V1's missing-input
dispatch failure remains archived; it never built or executed a case.

| Measure | Fixed 262,144 states | Memory-accounted growth |
| --- | ---: | ---: |
| Current support on native-live queries | 113/173 | 120/173 |
| Informative posterior | 95/173 (54.9%) | 95/173 (54.9%) |
| Informative late queries | 29/78 | 29/78 |
| Median peak retained states | 262,144 | 417,015 |
| Maximum peak states | 262,144 | 1,311,302 |
| Total processed transitions | 25.3 million | 68.1 million |
| Total charged inference/readout seconds | 182.3 | 532.9 |
| P95 charged time / allowance | 0.909 | 0.932 |
| Maximum process peak RSS | 916 MiB | 2,019 MiB |

The informative endpoints were exactly the same, with no gained or lost query.
The controller granted capacity 210 times across 18 streams. Six streams later
paused at the memory ceiling; other unfinished updates reached their time limit.
Allowing more work is operationally sound here, but 2.69 times the transitions
and 2.92 times the cumulative charged time did not improve informative coverage.

On the 95 informative comparisons, hidden-square Brier was 0.1817 versus 0.2532
for recorded v5 roots; king-location Brier was 0.3623 versus 0.5897. All-action
geometric exposure Brier was 0.00991 versus 0.01038. This subset included all
24 streams and 57 hazardous actions in seven games. The seed-paired 95% interval
for native-minus-candidate hidden error was [0.0582, 0.1175]. These conditional
prediction gains are not playing-strength evidence and do not erase missing
forecasts. The previous gate still fails; no threshold is changed afterward.

## Where the storage went

At large-state decisions, a median 64.0% of the elastic arm's retained objects
were historical nodes with neither pending contributions nor unfinished active
successors. Their completed probability had already flowed to later nodes, but
the global oldest-unfinished-layer rule still retained them. The count is derived
from live states minus queued states minus current endpoint states, using the
kernel's invariant that every unfinished historical node is queued.

In seed 659117115 Black at ply 59, the component held 1,311,302 nodes: 383,097
unfinished and 928,205 quiescent historical nodes, with no current endpoint.
Its oldest retained layer was 20. A second example, seed 659117117 White at ply
54, held 809,318 nodes, of which 544,351 were quiescent. These are inference
traces, not actual emergency moves or a claim that their positions were losing.

Structural estimates summed over final streams attributed roughly 39% of
elastic storage to cached move/probability menus, 25% to indices, 21% to repetition
maps and 15% to node objects. These approximate C++ structure sizes omit allocator
overheads and are not RSS measurements. Together with the quiescent counts, they
motivate a representation change rather than another capacity increase.

## Next hypothesis: retain contributions, retire consumed intermediate copies

Under the frozen model, a node's transition distribution depends on its board,
repetition context, event and model. Once an interior node has no pending or
active contribution, its accumulated incoming mass has already been propagated.
The hypothesis is that this object can be retired immediately, even if earlier
layers still have work. If new mass later reaches that same state, reconstruct
the node and propagate only that new increment. Existing successor contributions
remain untouched. Current endpoint nodes and all unfinished increments stay live.

This needs exact-reference and deliberately delayed-recreation tests before any
authentic-history comparison. Regenerating transitions may cost CPU, and removing
completed memoization may change scheduling ties, so memory savings are not a
strength claim. No new kernel or protocol is qualified by this report.

## Evidence

The remote preflight passed eight exact projection/metric comparisons and four
repeated capacity-denial/resume fixtures. The local artifact/arithmetic audit
verified 235 source/input pins, 468 sealed files, binaries, admission decisions,
coverage, costs, all-action score arithmetic and the paired interval. Twenty-four
disjoint CPU lanes were used; no GPU was needed. Supervisor 911461 completed and
was verified absent at 22:40:39 UTC.

- `benchmarks/plans/sketch5-elastic-frontier-histories-2026-11-17-v2.json`
- `results/sketch5-elastic-frontier-histories-2026-11-17-v2/review.json`
- `results/local-elastic-frontier-history-review-2026-11-17-v2.json`
- `results/local-elastic-frontier-storage-analysis-2026-11-17-v2.json`
