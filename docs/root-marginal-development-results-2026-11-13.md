# Direct marginal root weighting: completed development study

The two fixed fits completed on Sketch5, and **both failed the preregistered
development gate**. This candidate does not enter search, games or the selected
submission. The independent archive review passed after preserving a numerical
review failure and correcting its batch-shape mismatch. No strength result is
claimed.

## Question and implementation

Earlier raw joint-density models improved occupied-square probabilities when
renormalized over Misty's roots, but worsened empty-square probabilities. The
new hypothesis was to train directly for the combined piece-location
probabilities of the retained candidate set. Unlike a true-board classification
loss, this objective remains defined when the real full placement is absent.

The 38,529-parameter head uses frozen causal private-history and spatial
encodings, each candidate's enemy-piece placement, and explicit history-times-
placement features. It never receives referee targets as input. Targets enter
only the hidden-square categorical Brier training loss. Duplicate placements
split their learned mass across represented full states. Half the final mass
remains uniform over roots; no candidate is removed. The encoders are unchanged
raw epoch-24 checkpoints, one per fixed fit. The model has no playing hook.

## Evidence and resources

- Fit: 72 previously inspected release games, 36 paired groups, 2,286 eligible
  decisions and 60,302 root entries.
- Development: a separate 72 previously inspected release games, 36 groups,
  2,404 decisions and 65,551 root entries. These are consumed development data,
  not fresh test evidence.
- Both colors stay in their opponent/seed group. Five zero-context games remain
  in the dataset ledger, with empty arrays and explicit reasons. Loss weights
  are equal by eligible pair, eligible game within pair, then decision.
- Two fixed 24-epoch AdamW fits, learning rate 0.001, weight decay 0.0001,
  16-context minibatches, gradient cap 1. Final checkpoints only; both sealed
  before any development scoring. No checkpoint or passing-seed selection.
- Sketch5 seeds 2101136103/2101136104 on disjoint CPUs 48/49, one thread each,
  running in parallel under the parent compute/source locks. No GPU was needed
  for the small head and cached encodings. The complete study took 50.03 seconds;
  supervisor peak aggregate RSS was 1.71 GB. Per-fit training took 18.08/19.60s.

## Results

Means average decisions within games, games within paired groups, then groups.
Lower is better. Each raw control uses the corresponding frozen encoder.

| Development metric | Uniform | Structure only | Raw 2001 | New 6103 | Raw 2002 | New 6104 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All hidden-square Brier | .207965 | .207863 | .202919 | .204775 | .204097 | .207885 |
| Occupied-square Brier | .624993 | .624713 | .595587 | .604653 | .596013 | .606768 |
| Empty-square Brier | .098455 | .098346 | .102641 | .102168 | .103864 | .104764 |
| Represented-placement NLL | 2.633162 | 2.631121 | 2.416070 | 2.533114 | 2.388743 | 2.544300 |

Hidden-square gains versus uniform were **1.53% and 0.04%**, below the required
2%. Paired 95% intervals for absolute error reduction were
[-.002528, .008816] and [-.004970, .005448], both including zero. Neither fit
beat its raw control. Occupied squares improved versus uniform, while empty
squares worsened again. The second fit's empty-square regression interval
excluded zero.

On the fit games, hidden-square Brier fell from uniform .202595 to
.163038/.161374 (19.53%/20.35% reductions). The much smaller development gains
are evidence of a generalization problem, consistent with overfitting the small
set of own-game histories. They do not prove that the loss is intrinsically
unsuitable or that adding training games will fix it. Better fit-set prediction
is not a reason to integrate these weights.

The unchanged gate also required positive paired intervals, no regression in
occupied/empty-square error and represented-placement NLL, and both seeds to
pass. No criterion was waived and no fresh validation or strength games launched.

## Preserved engineering failures and repairs

1. Foundation V1 stopped at a game with no eligible post-opening contexts. V2
   retained such games, but a synthetic learning fixture failed for its new
   initialization. V3 added explicit private-history/placement interactions and
   passed all three fixed fixtures, including the previously failed seed, with
   the original loss threshold. It exported all 144 games and passed 144 private
   redaction plus 288 temporal-prefix checks.
2. A separate data audit bound every cached root, target, hidden mask, baseline
   weight and multiplicity to the original sealed arrays. Four consumed fit games
   qualified the optimizer weighting, checkpoint round-trip and 16 gate rejection
   cases. These fixture weights are never selected.
3. Remote study V1 stopped before training: Sketch5's Python lacks
   `hashlib.file_digest`. V2 uses streaming SHA-256 and runs the consumed-fixture
   checks on Linux before training. Its fit seeds are fresh; no V1 fit existed.
4. Archive review V1 exceeded its 2e-6 score tolerance when reexecuting positions
   singly. V2 matches the original 16-position evaluation batches and padding,
   keeping the same tolerance; it also replaces a warning-producing BLAS
   bootstrap product with explicit arithmetic. It reexecuted all 9,380 model/
   context combinations with maximum difference 1.90735e-6. Independent metric,
   paired-bootstrap and gate calculations passed. The V1 failure remains saved.

## Next research decision

Do not run another small head/learning-rate sweep on these 72 development games.
This result shifts the next question toward whether broader, more diverse
private-history/candidate-set training data can generalize. First inventory
existing own-game and eligible public-game caches, check their candidate-root
availability and trajectory overlap, and estimate the cost of collecting
authentic missing roots. A future corpus/fit needs its own frozen grouping and
fresh validation. No new collector or fit is registered by this report.

## Reproduction and state

Protocol: `benchmarks/plans/sketch5-root-marginal-development-2026-11-13-v2.json`.
Results: `results/sketch5-root-marginal-development-2026-11-13-v2`.
Closed status: `results/root-marginal-closed-status-20261113-v2.json`.
Independent review: `results/local-root-marginal-review-2026-11-13-v2/review.json`.
The supervisor 2430945 was verified absent at 20:09:02 UTC; terminal completion
was 20:08:32 UTC. One closed fetch is archived in
`results/root-marginal-preparation-2026-11-13/closed-v2-fetch.txt`.

The selected submission, defaults and all frozen checkpoints remain unchanged.
No arena upload or GitHub push occurred. Automations remain paused; the top-five
goal is active and unachieved. This turn completed a new experiment and audit,
not a wait or a blocked goal.
