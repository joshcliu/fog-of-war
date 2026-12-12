# Fixed material budget: isolated mechanism test

The candidate changes one setting on the frozen Linux combined-correctness,
Idle Budget, catastrophe-shortcut parent: `_hv_prune_pmax` is 1 instead of 8.
It retains adaptive severity weighting, the existing 12 cp base threshold,
100-board reference, material/king risk calculations, search, belief retention
and clock policy. Disabling adaptive mode would select a different frequency-only
policy and is deliberately not this experiment. The explicit
`--fixed-material-budget` flag is off by default.

The motivation is the completed [120-game loss review](king-risk-census-2026-11-07.md):
material deterioration usually precedes the terminal king-danger episode.
The existing threshold becomes more permissive simply because more worlds are
retained, although retained count is not confidence. Fixing its existing base is
one bounded hypothesis, not a threshold sweep or a demonstrated correctness fix.
It could also suppress successful sacrifices.

## Registered diagnostic

Protocol: `benchmarks/plans/sketch5-fixed-material-proxy-2026-11-07-v1.json`.
Runner: `benchmarks/misty_fixed_material/probe.py`.
Job: `sketch5-fixed-material-proxy-v1`.
Output: `results/sketch5-fixed-material-proxy-2026-11-07-v1`.

Select the first game of each color against each of five opponents, without
filtering outcomes. Within eligible private turns, select four fixed quantiles
with at least 800 reported worlds and the first/last with at most 100. There are
no replacement games for missing categories. Use fresh matched diagnostic RNG
seeds starting at 72630101, with the range through 72630250 reserved.

The guard receives only saved private observations, hypothetical search roots,
action values and its recorded input action. The original mixed strategy was not
logged, so test both a point policy and a uniform policy. The original support
size controls the threshold, but the available at-most-32 saved roots stand in
for the original up-to-1000 guard samples. This is explicitly a mechanism proxy,
not reconstruction of the original decisions or strength evidence.

Require every selected comparison to finish legally, exact repeated default-off
results, exact enabled parity for small support, at least one changed choice with
lower expected flagged material loss, and zero changed choices with increased
sampled immediate king danger. Any integrity/resource error stops for review.
A failed gate means no games, rerolls or threshold sweep. A pass permits only
separately registered full-controller parity/latency and safety checks; this
diagnostic cannot launch strength games.

Sketch5 owns source and compute locks, pinned CPUs 126/127/254/255, nice 10,
8 GiB address space and 6 GiB process-tree RSS. The diagnostic has a 30-minute
wall budget and makes no Stockfish queries, solver calls, builds or new games.
Frozen artifacts, defaults and the arena submission remain unchanged.

## Completed result: gate failed

All 58 selected contexts and 116 comparisons completed in 4.00 seconds with
about 66 MB peak process-tree RSS. Repeated default-off and small-support parity
passed. A closed-artifact inspection verified all 388 input hashes and the saved
private-input hash. There were no infrastructure errors.

The candidate changed four comparisons, covering two distinct positions. All
four reduced the surrogate flagged material loss, but two comparisons of the
same position increased sampled immediate king danger. This fails the declared
gate; no controller tests, safety games or strength games are admitted for this
variant.

In Auxiliary 72120201 Black at ply 111, both proxy policy styles changed `g7h6`
to `b5b3`. Expected flagged material loss fell from 15.625 cp to zero, while king
danger rose from 0/32 to 1/32 roots. The source explains the coupling: material
filtering removes the original action from the candidate pool, and the king-risk
step then searches only inside that material-filtered pool. A world with king
loss contributes to king risk rather than material risk, so zero flagged material
loss does not mean overall safety.

This was an isolated catastrophe-guard test. The later independent king guard
was not executed, and the proxy does not reconstruct the original guard sample;
these are not demonstrated final-move regressions or extra lost games. The
failed gate remains binding. Any future guard-composition hypothesis needs a
separate protocol and fresh validation; simply tuning this threshold again is
not justified.

- [Diagnostic gate](../results/sketch5-fixed-material-proxy-2026-11-07-v1/gate.json)
- [Closed inspection](../results/coverage-followup-2026-11-07/fixed-material-proxy-closed-review.json)
- [All comparisons](../results/sketch5-fixed-material-proxy-2026-11-07-v1/analysis/comparisons.json)
