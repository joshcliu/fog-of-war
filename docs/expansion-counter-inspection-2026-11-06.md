# Expansion statistics: confirmed mechanism and tested ablations

## November 7: closed-screen census of post-search risk increases

A read-only census now covers both sides of all 24 independently audited games:
2,011 decisions, including 1,005 candidate and 1,006 parent decisions. It verifies
the raw input hashes against the terminal audit and uses only recorded guard
inputs, outputs, values and private risk tables. It runs no engine, referee or
counterfactual game. The expansion-statistics candidate remains rejected at
13/24; this analysis does not change that result.

| Completed override stage | Candidate: changes / higher risk | Parent: changes / higher risk |
| --- | ---: | ---: |
| Material check | 107 / 2 | 79 / 7 |
| Catastrophe check | 13 / 3 | 31 / 7 |

Ten stage overrides changed a zero-risk proposal to a positive-risk action in
the complete independent table. Later stages restored zero sampled risk in
nine of those ten decisions. The one exception was candidate
`screen-72480103-black`, ply 27: search proposed `e8e7`, with risk **0/109**;
the catastrophe stage changed it to `e3f2`, risk **37/109**. All 109 retained
boards were scanned. The final guard kept the pawn capture, whose recorded
value was -0.29944, because the king escape's value -0.76152 was outside the
unchanged 0.2 band. The actual move ended the game by making the king capturable.
This is not a missed scan or empty-belief fallback. It does not establish that
the king escape would win the continued game, or that the retained set was exact.

There was also a final parent loss after a positive-to-higher-positive
catastrophe override in `screen-72480102-black`, parent White at ply 66:
`e6e1` had recorded risk 16/1,000 and the replacement `h1h2` had 123/1,000.
These are conditional sample fractions, not calibrated probabilities. A
different earlier positive-risk override in `screen-72480101-white` occurred
on the parent's eventual winning trajectory, so increased risk is not itself
proof that a move is inferior.

The frozen `engine_v2.py` explains how this interaction is possible. In
`hv_risk`, a world with an immediately capturable king increments `kf` and skips
the material-loss calculation in the `else` branch. The material eligibility
step then considers material risk alone; the subsequent king step compares
only value-comparable eligible moves. The independent final king guard also
uses a 0.2 band. Thus a replacement can pass the material criterion while
increasing king exposure, and neither later check necessarily reverses it.
The logged override is established; its exact internal material scores were
not logged, so attributing this particular redirect to that branch remains an
inference from source.

A future isolated test could constrain postprocessing not to worsen the search
proposal's measured immediate king risk. It must preserve deliberate risk chosen
by search, distinguish completed tables from missing evidence, and validate
full continuations on fresh inputs. This is separate from a blanket minimum-risk
policy, which prior retrospective analysis found could introduce losses. The
small observed activation count does not justify expecting the whole strength
gap to disappear. No new policy, threshold, running cohort or default changed;
the pending belief-instrumentation preflight remains the next registered work.

Evidence: [complete census](../results/expansion-risk-pipeline-inspection-2026-11-07/inventory.json),
[read-only script](../benchmarks/misty_expansion_counters/risk_pipeline_inventory.py),
and [earlier risk calibration limits](misty-risk-calibration-2026-11-04.md).

The frozen selector uses the solver's action-visit counters for its exploration
bonus. A full-width equilibrium pass increments every action's count even when
no new search node is selected or expanded. Conversely, `select_leaf` changes its
random stream and returns a leaf without updating these counts. This is visible
in both the frozen Mac source and the archived combined Linux release.

This could explain a failure mode that faster end-of-turn material checks do
not address: a branch can acquire many recorded visits without gaining deeper
lookahead. Its exploration bonus can shrink while its initial leaf evaluation
remains unchanged. This is an implementation observation and a hypothesis about
search quality, not an established explanation of any lost game.

[Obscuro Appendix C.4](https://arxiv.org/html/2506.01242v2#A3.SS4) describes
visitation statistics collected during expansion and alternates the exploring
player after expansions. Our implementation's solver-pass statistics are a
different choice. The paper comparison motivates testing that difference; it
does not establish that a replacement will improve this bounded implementation.

## Exact source locations

In `.build/misty-macos-descendant-diagnostic-v1/source/fow_rust/src/lib.rs`:

- `eq_puct` at line2331 reads `visits`, `visit_count`, `value_sum` and
  `value_sq_sum` from the equilibrium information set.
- `eq_traverse` increments information-set visits at2402 and every traverser's
  action count/value statistics at2434–2436. The merged path does likewise
  at2523 and2550–2552.
- `select_leaf` at2965–3034 reads these statistics but does not count selected
  expansion edges.

The archived Linux release
`results/sketch5-fogitos-ep-repair-2026-11-05-v1/fogitos-v4.zip` contains the
same selector under `sources/misty/fow_rust/src/lib.rs`, beginning at3072.
Its corrected counterfactual pass accumulates the same visit fields and commits
them at3829–3837. This is separate from the previously repaired reach weighting
and regret initialization. No archived source has been modified.

## Bounded next check

`benchmarks/plans/macos-expansion-counter-diagnostic-2026-11-06-v1.json`
registers six synthetic cases: both colors and three solver APIs. It records
32 selection-only calls and eight solving-only passes on a fixed equal-valued
tree. An independent scalar calculation predicts how the existing bonus
changes. A second fixed tree with a lower-valued frontier records whether
32 later selections inspect that branch after16 solver passes.

The runner uses the existing frozen native module, with no compilation,
Stockfish, chess games, alternate policy, or hidden information. It must wait
for the current24-game native-exchange screen and independent terminal review
to release the local compute slot. Its protocol includes source/native identity,
inherited-lock checks, a90-second job limit and fresh72420101–72420112 seeds.

At registration, syntax has been parsed but **the diagnostic has not run**.
A positive mechanism result warrants a separate correction experiment; it does
not select a playing candidate. Private-history applicability, safety and fresh
strength comparisons would remain necessary. The Linux five-opponent roster
continues unchanged, and its results will not be used to tune this diagnostic.

## Follow-up source review, before running the diagnostic

[Student of Games, Search via GT-CFR](https://pmc.ncbi.nlm.nih.gov/articles/PMC10651118/)
also separates solver updates from expansion statistics. Its description updates
visit counts along the sampled trajectory after adding the new public state.
This supports examining the separation, but its public-tree algorithm is not
identical to Obscuro's one-sided game-tree expansion.

A repair must use new fields. The existing `visit_count` and `value_sum` are
also read by root-value reporting and the final policy pipeline; repurposing
them would silently change more than expansion. Default-off parity must include
those consumers as well as solver regrets and random-number consumption.

The smallest causal ablation would separate only the expansion visit counts,
keeping the current Q and variance formulas fixed. That would test the count
mechanism, not reproduce the entire paper formula: the current implementation
also estimates variance from solver visits and Q from historical value sums.
An eventual paper-oriented variant needs separately specified expansion samples
and current conditional action values. These are distinct hypotheses, not
changes to bundle into a single unexplained candidate.

Before any playing integration, specify how unsuccessful selections and deadline
cancellations are counted. A selection can hit a terminal or KLUSS boundary;
a valid selected frontier can still fail to expand before the deadline. The
controller must commit a completed expansion's path statistics exactly once,
discard an abandoned pending path, and clear per-search state on reset. Tests
must cover those paths, shared information sets across roots, both colors and
all supported solver entry points. No correction has been installed or tested
by this source review.

## Completed diagnostic and isolated ablation

The frozen-native diagnostic completed on November6at22:47UTC. All six cases
matched the independent arithmetic prediction. After eight solve passes, both
actions had eight solver visits; selections alone left all those statistics
unchanged. All six biased-frontier cases selected the favored child32times and
the underestimated child zero times. Original source/native hashes and the
registered protocol were verified. No chess games or changed policy ran.

The separately registered count-only ablation is
`benchmarks/plans/macos-expansion-count-ablation-2026-11-06-v1.json`.
It builds a copied frozen crate, preserves Q and variance, and adds default-off
per-search expansion counts. A selected path is committed exactly once only
after successful child evaluation/seeding. Terminal selections abandon pending
paths; all search-reset modes clear counts without repurposing solver fields.

Its synthetic comparison uses eighteen fixed-work cases: both colors, three
solver APIs, and1/8/32solver passes per expansion. A deliberately underestimated
frontier reveals a better continuation only if explored. Original/default-off
trajectories must match exactly; lifecycle contracts must pass. Admission to a
later private-history study requires discovering that branch in every stress
case, improving at least one parent case and regressing in none. Failure ends
this ablation without rerolls. The test is running; no result or strength claim
is available yet.

## Ablation results, November 6

All three registered diagnostics completed with closed, successful process
ledgers and verified source/native hashes. Separate metadata reviews are saved
inside each output directory. The original frozen module and each rebuilt
module with its feature off produced exactly matching complete toy trajectories.

| Variant | Better continuation discovered | Result |
| --- | ---: | --- |
| Original solver-derived statistics | 0/18 | Mechanism control |
| Separate expansion counts only | 12/18 | Failed all six 32-pass stress cases |
| Separate expansion counts and uncertainty samples | 18/18 | Passed synthetic gate |

The second ablation is registered as
`benchmarks/plans/macos-expansion-statistics-ablation-2026-11-06-v1.json`.
It repeats the frozen count-only control on fresh matched seeds. Each successful
expansion commits a snapshot of the existing Q estimates for available actions
at each visited information set. Unselected actions receive those value samples;
only the selected action receives a selection count. Two ±1 prior samples and
the existing standard-deviation convention are retained. Extra solver passes
cannot alone shrink this expansion-derived spread. Historical solver-mean Q,
regret updates, mixture probabilities and evaluator remain unchanged.

Four independent arithmetic cases verified nonzero and zero moments/PUCT,
invariance to 128 additional constant-value solves, and abandoned-path behavior.
All three reset modes cleared populated sample tables. The inherited lifecycle
checks covered both colors, shared information sets, failed/repeated seeding,
terminal cancellation and separation from solver state.

These are intentionally synthetic causal comparisons, not held-out chess
validation. Fresh RNG seeds do not make the repeated toy structure independent
real-game evidence. The uncertainty term is a search heuristic, not a calibrated
probability estimate. No strength games or playing adapter followed this pass.

## Required before integration

The Linux combined release has a `seed_once` early return after assigning child
values. A completed expansion through that path must still commit the new
statistics. Its `seed_once` field also changes the source anchors, so the current
old-substrate patch intentionally cannot be applied blindly. A separate copied
combined release must preserve first-infoset seeding and use its corrected
`equilibrium_pass_reach_weighted` API for parity/mechanism tests. Exercise KLUSS
boundary refusals and full private-history turns before any fresh safety or
strength screen. The running Linux roster and all frozen modules stay unchanged.


## Combined-correctness integration, November 6 at23:10UTC

The exact frozen v4 release was copied into separate parent/candidate Mac builds;
Linux modules were not imported on Mac. The new patch preserves the private
castling partition, reach-weighted solver and seed-once initialization. It factors
the expansion-statistics commit into one helper called on both successful
seed_expansion paths, including the initialized-minimizer early return.
Invalid, empty, abandoned and duplicate evaluations cannot manufacture visits.
The Python hook is disabled unless FOW_EQ_EXPANSION_STATS=1; the explicit adapter
requires the complete combined-correctness/Idle Budget/catastrophe-shortcut base.

Six build/test processes completed. Independent216-pass counterfactual-regret
oracles and14castling partition controls matched the parent exactly, as did
seed-once state-preservation tests. Feature-off matched full native trajectories;
feature-on discovered the underestimated continuation in18/18legacy and6/6reach
weighted cases. Both-color early-return commits and four KLUSS boundary controls
passed. This is a Mac port, not a Linux validation.

The separate private-controller protocol completed23processes. All4fixed-work
private contexts changed selection paths; two feature-off fingerprints matched
exactly. All paired normal-budget contexts preserved legal moves, private inputs,
king checks, timing and evaluator health. The example white-opening-041 is a
historical fixture ID, not a claim about the acting color. Under its1.85-second
budget, parent/candidate ended at341/6860tree nodes and selected7/176distinct
expandable leaves. The parent returned None on96,128of96,135selection attempts;
the candidate returned None on8,028of8,204. None can mean terminal or excluded
frontier: this trace alone does not distinguish those causes. The selected move
changed from g7f6 to g4f5; no oracle claims that the latter is better.

The applicability gate admits separately registered wire safety only. Eight fresh
capped games are now running as macos-expansion-wire-safety-2026-11-06-v1, with
ordinary history updates and no replay-state injection. No strength conclusion,
default change, Linux upload or arena submission follows from these diagnostics.


## Safety outcome and fresh full-game comparison

All eight ordinary-history safety games completed without a technical failure.
They scored one win and seven draws at the 80-ply cap; this is not a strength
result. The independent review verified all raw public/private frames, endings,
clock charges, native/source identities and commands. All 20 corrupted-record
controls were rejected. Main-belief exhaustion still occurred in one short-clock
game, with seven candidate and 20 parent emergency decisions on divergent
trajectories. This repair does not recover lost belief support, and those counts
must not be interpreted as a controlled recovery improvement.

A separate 24-game parent comparison is running as
`macos-expansion-statistics-screen-2026-11-06-v1`. It uses the unchanged safety
artifacts, fresh balanced seeds 72480101–72480112, 180+2 clocks and the standard
1,000-ply cap. Its schedule/selection harness and independent-review corruption
controls passed before the first game. The threshold is at least 15/24 with zero
forfeits and a clean terminal audit; Linux portability and fresh Linux strength
remain separate requirements. No automatic confirmation or promotion is enabled.
