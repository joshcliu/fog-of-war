# Joint hidden-placement learning — November 13

The study completed at 03:18:57 UTC in 34.7 minutes. All execution, private-input
and provenance checks passed. **Both joint models failed the scientific gate.**
The outputs are fetched and frozen; supervisor 3182661 is absent. No model was
integrated, no strength games were launched, and the default bot is unchanged.

| Training seed | Control test log loss | Joint test log loss | Relative reduction | Joint CPU p95 |
|---|---:|---:|---:|---:|
| 101140001 | 0.515109 | 0.506756 | 1.62% | 166 ms |
| 101140002 | 0.513165 | 0.503641 | 1.86% | 165 ms |

Both gains have positive paired 95% intervals, but neither reaches the required
5% reduction. Seed 101140001 also worsens sampled Brier error on occupied hidden
squares by 0.01345; its paired improvement interval is [-0.01520, -0.01169].
Seed 101140002 slightly improves that metric, with an interval crossing zero.
All current-observation checks and CPU latency gates pass. Latency includes the
complete private prefix, 64 proposals and the official observation check; it is
not a measurement of arena hardware.

The primary test contains 545 eligible games in 245 families. Nine short test
games remain reported but have no post-opening metric. Independent likelihood
replay checked all 109,490 validation/test decisions per selected model, with a
maximum discrepancy below 0.00000048. The local completion receipt verifies all
3,193 local pins, one remote pin, 4,680 private streams and 64 checkpoint/prediction
pins, and freezes 7,439 fetched files (378.6 MB):
`results/joint-belief-learning-completion-2026-11-13-v1.json`.

Interpretation: sequential conditioning helps likelihood a little, but does not
yet provide a consistently better sampled representation. The next diagnostic
asks whether proposals violate piece-type inventories implied by private captures.
This is a new training-only mechanism question, not a relaxation of the failed gate.

## Why this experiment

Earlier action-value learners failed their held-out decision gates. Replay
analysis also found decisions whose sampled worlds omitted a dangerous
arrangement, and positions where the retained belief already excluded the true
board. This motivates studying the representation of hidden arrangements before
adding another move-selection override.

The joint decoder constructs a placement one square at a time. Both arms share
the private-history encoder, architecture, initialization, game batches, observed
pieces and inventory constraints. The control receives a constant prefix token;
the joint arm sees the previously proposed piece. Both still have dependencies
through the inventory constraints. Joint prefixes also include forced visible
pieces, so this comparison is not a pure isolation of hidden-piece correlations.

## Frozen data and evaluation

The completed public collection contains 2,000 eligible games: 1,208 new IDs and
792 cache reuses. Both teams were top 20 and used the active versions in the saved
snapshot. Selection did not depend on outcomes. The collection audit found zero
failures and a minimum request spacing of 1.049 seconds.

Combining this with the earlier cache yields 3,118 unique games. The frozen
inventory keeps 1,204 old training games (490 groups), 582 fresh validation games
(261 groups), and 554 fresh test games (245 groups). It excludes all 706 old
holdout games and 72 new games connected to prior families. Families include
duplicate move transcripts, shared first 24 plies and adjacent games in the same
team/version matchup within 30 minutes.

Every used replay must pass the official rules/private-view audit before fitting.
Inputs contain only the player's observations and own executed actions. Referee
boards supply labels after that export; hidden opponent actions and outcomes do
not enter the model. At least 50 post-opening families per evaluation split must
remain after export.

There are four fixed fits: two arms × two independent seeds, eight epochs each.
Validation selects all four checkpoints before any test evaluation. Each joint
seed must achieve at least 5% lower post-opening placement log loss, a positive
paired family-bootstrap 95% lower bound, no worse sampled overall/occupied-square
Brier error, valid current-observation proposals, and CPU p95 of at most 0.25
seconds for the full private prefix plus 64 proposals and observation audit.

## Qualification and execution

The earlier foundation passed mechanics, private-input, inventory, sampling and
grouping checks. Two additional local qualifications passed before registration:

- Synthetic batching, game weighting, optimizer and invalid-mask contracts.
- Independent conditional-likelihood replay on two training-only development
  games: 244 decisions per arm, maximum discrepancy below 0.00000036; 16 sample
  contexts per arm; paired-bootstrap controls. No real-data optimization occurred.

The executable protocol is
`benchmarks/plans/sketch5-joint-belief-learning-2026-11-13-v1.json`, with 3,193
local input pins and one remote Python pin. The upload verified 3,192 files;
server-owned environment/evidence files are verified in place rather than copied
back. Supervisor **3182661** was verified live at **02:44:23 UTC**, after CPU
preflight, in the private-stream export stage. No previous study was restarted.

The parent owns both source and compute locks. Export uses up to 64 disjoint CPU
lanes; fitting uses up to four available GPUs with separate CPU lanes, or the
registered CPU alternative. Per-worker and aggregate memory limits and a
four-hour supervisor limit apply. Actual allocation is saved in the study.

Read current state with:

```sh
python3 scripts/remote_joint_belief_status.py --id sketch5-joint-belief-learning-2026-11-13-v1
```

Do not rerun this completed study or overwrite its pinned sources and artifacts.
The all-stage runner completed export, fitting, sealed evaluation and review.

## Limits

A proposed placement can match the current observation and piece inventory
without being reachable through the entire observation history. Hidden enemy
castling and en passant histories are not reconstructed. These samples are not
certified Misty belief states and are not inserted into its exact belief. Even
an offline pass requires a separately designed integration experiment before
claiming reduced belief exhaustion or improved playing strength.
