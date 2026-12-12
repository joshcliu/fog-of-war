# Preserving unfinished inference: authentic-history result

The 48-filter Sketch5 study completed and FAILED its usefulness gate. Integrity,
clock, representation and prediction gates passed. The frozen playing release
and prior negative studies remain unchanged; no games or promotion are admitted.

Both arms replayed the same 24 archived frozen-v5 private histories, using the
same learned opponent policy, 262,144 retained-state limit and 35% of the original
turn allowance. Twenty-four disjoint four-logical-CPU lanes ran in parallel, with
a 4 GiB address-space limit per child. This was development inference on recorded
play, not a tournament or untouched confirmation set. Opponent moves and referee
boards were unavailable to inference; truth scoring followed the sealed forecasts.

| Measure | Old weighted updater | Preserving frontier |
| --- | ---: | ---: |
| Histories hitting state capacity | 19/24 | 18/24 |
| Queries with current support | 96/176 | 104/176 |
| Fully completed queries | 77/176 | 76/176 |
| Informative queries on native-live endpoints | 78/174 (44.8%) | 80/174 (46.0%) |
| Informative queries from ply 40 onward | 21/80 (26.3%) | 22/80 (27.5%) |
| P95 charged update/readout divided by allowance | 0.911 | 0.910 |
| Maximum process peak RSS | 572 MiB | 617 MiB |

Informative means the unresolved-mass bound is at most 0.10 under the assumed
opponent model. The registered requirements were at least 75% informative coverage,
50% late coverage, 90% current coverage and a ten-percentage-point informative gain
over the control. None of those coverage/gain requirements passed. The component
retains its work at capacity, but retaining it does not ensure forward progress.

On the 80 informative comparisons, hidden-square Brier error was 0.1755 versus
0.2323 for the recorded v5 roots, a 24.5% reduction. King-location error decreased
44.6%; geometric king-exposure error across legal actions decreased 39.6%. The
seed-paired 95% interval for native-minus-frontier hidden error was [0.0312, 0.0933].
These are conditional results on the informative subset, not gains across all
turns or evidence of winning more games. The subset contains all 24 streams and
134 hazardous actions in seven games. Geometric exposure does not model terminal
wins/draws and is not a win probability or a deployed action override.

## Concrete capacity stall

In seed 131718401, the frozen-v5 Black stream reached 262,144 retained states at
ply 19. It still had 2,253 current states, but 166,767 pending nodes and an
unresolved-posterior bound of 0.951. At ply 21 it had no state at the new endpoint.
The update used only 12 ms of its 1.75-second allowance: the next required
allocation was blocked by capacity. At plies 23–29 it again used about 11 ms and
advanced only a few transitions. The queue and contributions were preserved;
they could not catch up. This is capacity backpressure, not contradictory evidence
and not a search timeout. In this inference-only study no fallback move was played.

There are also useful partial results. In seed 131718408 Black, inference was
incomplete at plies 49 and 57 but its unresolved bounds were respectively 0.00364
and approximately 1.09e-7, yielding informative forecasts without finishing every
branch. This shows why completed inference and sufficiently resolved inference
should be measured separately.

## Next bounded hypothesis

The next question is whether a resource-accounted frontier can keep useful work
moving at the same deadline. A fixed state-count threshold is only a proxy for
memory. Record actual resident and virtual memory, node/index/menu/repetition
storage and blocked allocation reasons. Compare a frozen preserving-frontier
control against a candidate that grows its allocation allowance only within an
explicit process-memory reserve. Keep the model, scheduling and time unchanged
for that first comparison; test capacity-aware scheduling separately afterward.

The present peak RSS does not establish available virtual-address headroom or
justify unlimited growth. No successor implementation, protocol or seeds are
registered yet. Any candidate needs interruption/capacity checks and fresh private
histories before games. Do not rerun these failed cases as new validation. A full
memory frontier must retain a resumable representation or explicitly disclose an
approximation; it must not silently report an empty completed belief.

Longer term, preserving observations and a sufficient representation matters more
than retaining every expanded object forever. Exact merging and safe retirement
are qualified here; bounded-memory external storage or reconstruction is not.
Search-tree reuse across changed information sets also remains separate from
preserving the belief updater.

## Audit and artifacts

Eight fresh preflight cases checked projections, exact Python-rule probabilities,
partial bounds and all-action metrics. The local audit verified 231 source/input
pins, 120 sealed files and all three binary hashes, then recomputed coverage,
cost, action-score arithmetic and the paired interval. The native scoring rules
were cross-checked in the remote preflight, not re-executed on the laptop.

- Protocol: `benchmarks/plans/sketch5-weighted-frontier-histories-2026-11-17-v1.json`.
- Canonical forecasts and review: `results/sketch5-weighted-frontier-histories-2026-11-17-v1/`.
- Independent artifact/arithmetic receipt: `results/local-weighted-frontier-history-review-2026-11-17-v1.json`.
- Supervisor 881841 completed at 22:24:36 UTC and was verified absent at 22:24:52 UTC.
- No source/compute worker remains from this study. Automations stay paused.
