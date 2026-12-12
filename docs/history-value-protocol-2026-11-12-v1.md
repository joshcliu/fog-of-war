# Private-history root-value diagnostic

Registered question: does memory of authentic private observations improve
prediction of game outcomes beyond calibrated current search values and a
current-observation neural model? This is a component study for an eventual
information-aware search evaluator. It is not a claim that an actual-world
outcome is an equilibrium value, or that a predictor trained only on selected
actions can safely rank arbitrary hypothetical actions.

## Data and targets

Use only the 96 screen games of the completed, independently audited Linux
continual V3 and discovery V1 cohorts. Exclude one crashed game's strategic
labels and five exact duplicate trajectories, preserving those exclusions.
Union both colors of each original seed, duplicate trajectories and matching
first-24-ply histories into 43 families. Keep all four previously examined
continuation-pilot families in training. Hash-order remaining family IDs using
the fixed `value-split-v1` namespace: first 12 test, next 8 validation, remainder
training. Inventory contains 46 train, 16 validation and 28 test games across
23/8/12 groups before filtering eligible turns. No outcome determines a split.
These are development holdouts from historical screens, not fresh confirmation.

Export the candidate's reached decisions at plies 24 through 120 inclusive.
No minimum survival beyond the decision, material threshold, loss selection,
or favorable score filter. Games without a qualifying turn are reported.
All legal emergency decisions remain; missing search values have a missingness
indicator. The sole target is final expected points (win 1, draw .5, loss 0)
under the recorded continuation policies. Forfeits do not become chess-value
labels. Each family has equal weight, then each game within it, then each turn.

Features come from the acting player's recorded protocol prefix and private
metrics: current observation, last observed content and observation age per
square, selected own action, own clock, ply, root search value/missingness,
compatible-world count, side, and fixed own/opponent policy IDs. Memory is stale
last-seen information, not asserted current truth. Canonicalize Black by rank
reflection and piece-color exchange. Full referee boards, other-player messages,
future observations, final scores, game IDs and seeds are absent from features.
Labels and bookkeeping stay separate. No model reads the test file during fit.
The exact opponent ID is a study condition, not a claim that an unknown arena
opponent's policy is available at deployment.

## Fixed model comparison

Three arms, each trained under both fresh seeds 89710001 and 89710002:

1. Calibration: logistic linear model of the 30 private scalar features,
   including search value, visible piece counts, clock, uncertainty and policies.
2. Observation: two 16-channel 3x3 convolutions, 4x4 pooled board, 64-unit board
   embedding, then a 64-unit head with action/scalar inputs. Memory channels
   duplicate the current view and have zero age.
3. History: identical architecture, with true last-seen private contents/ages.

Use 40 epochs, batch 128, AdamW, weight decay .01, gradient clipping 1, learning
rate .02 for calibration and .001 for neural arms. All CPU tensor threads are
one. Keep every checkpoint. Select earliest minimum validation group-mean
Brier epoch independently per arm/seed. Finish all six fits before opening test
predictions; no winning-seed selection, retries, tuning or extra epochs.

Before fitting, require private-field rejection, past-memory, future/opponent
isolation and equal-group-weight contracts. Independently reconstruct every
exported private prefix, own action, clock, private metric and label from sealed
evidence; require disjoint groups, at least 20/6/10 train/validation/test groups,
unchanged inputs and unchanged qualified Torch runtime. Qualification failure
stops before fitting. Failed studies use separate versions and fresh seeds.

## Resources and decision rule

Run on Sketch5 under one compute/source owner. Up to six parallel fitting lanes,
each two physical cores/four logical CPUs, selected from actual availability;
8 GiB inherited per-process address-space limit, one Torch/BLAS thread. No GPU
needed for these small fixed-data models. If memory supplies fewer lanes,
serialize within each lane without changing steps. Each fit has 1,800s, final
evaluation 600s. Record allocation, environment, provenance and all failures.

The history arm must, for **both seeds**, reduce group-mean test Brier loss by
at least 5% against **both** calibration and observation arms. Require positive
paired family-bootstrap 95% lower absolute gain (10,000 draws, seed 89720001),
and no >.02 absolute Brier regression for either side or any recorded own or
opponent policy. Measure model-only CPU inference after warmup: 200 batches of
32 views, p95 <=20ms for each history seed. Feature construction time is excluded
and must be measured in a later deployment qualification. A separate reader
recomputes labels, selection, group losses, subgroups, bootstrap and latency
from saved artifacts; no fitting code is imported for that review.

A clean predictive failure completes the study and rules out integration of
these checkpoints. A pass supports a new prospective, multi-policy branched
continuation study with unchanged selected models; it does not authorize games
or replacement of search-frontier values. Those queries require coherent joint
private histories and suitable continuation targets. No automatic default,
arena upload or claim of stronger play follows this root-value diagnostic.
