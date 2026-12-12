# Paired advantage: next bounded learning question

Status: design fixed before fresh collection; implementation, qualification,
hash registration and dispatch are still required. No job is launched by this
document. Preserve the completed failed action-value learner and every corpus.

## Hypothesis and controlled change

The previous learner improved between-position prediction but worsened
within-position action contrast. Compare two objectives on the **same** frozen
public encoder and the same ActionValue Representation architecture, inputs,
training examples, initialization seeds and optimizer settings:

* Absolute: the prior mean action-outcome binary cross-entropy objective.
* Paired: squared error between `sigmoid(logit_alt) - sigmoid(logit_original)`
  and the mean paired continuation return difference, weighted equally by
  source family as before.

Only the learning objective and its corresponding validation selection metric
change. Absolute selects earliest minimum validation Brier; Paired selects
earliest minimum validation action-gap squared error. Both select the alternative
only when its predicted value strictly exceeds the original. Ties retain the
original; there is no tuned margin or test-dependent override threshold.
This is supervised policy improvement from controlled returns, not a full RL
self-play system or a faithful implementation of Dueling DQN.

Implementation clarification before collection: censored outcomes retain [0,1]
return intervals. The paired loss is squared distance to the resulting action-gap
interval; validation uses its worst-case squared error, and advancement uses
conservative return gains and baseline-lower minus candidate-upper error bounds.
This adds no censor-based example filtering. The strict auditor is versioned to
replace its hardcoded four repeats with the registered repeat count; all other
private-state, rules and execution assertions are retained.

Use only the prior corpus's 454 training parents/452 families (four repeats per
action). Do not fold its consumed validation/test into training or select models
using those consumed outcomes. Fresh validation/test receive more repeats to
measure ranking more reliably; training labels stay unchanged for both arms.
Frozen teacher checkpoint and all numerical/private feature conventions are
those in the action-value corpus V2 protocol, including nominal 180-second clock
features. Train two seeds per objective: 100390001 and 100390002, 100 epochs,
AdamW learning rate 0.001, weight decay 0.01, gradient cap 1, batch 64 parents.
Use identical initial weights and minibatch ordering across objectives for
each seed. No architecture/learning-rate sweep or extra fits after failed gates.

## Fresh evaluation collection

Plan 256 new source episodes, indices 0–127 intended for validation and 128–255
for test. Cycle target plies 24,25,32,33,40,41,48,49,56,57,64,65. White/Black
source seeds are `100110001 + 10*i` and `100110002 + 10*i`. Each eligible parent
has the original move and the existing highest-solved-probability alternative,
then 16 paired repeats. Repeat `j` uses future seed `101210000 + 1000*i + 10*j`,
with the unchanged side offset. Maximum 8,192 continuations; all failures,
ineligible sources, draws and censored results remain in the denominator/report.
Do not replace sources or rerun failed seeds.

A static pre-execution check moved the future-seed base from the unexecuted
design's 100210000 to 101210000: the earlier interval overlapped the fitting
seed integers. No source, continuation or model had been run or registered.

Before opening continuation outcomes, group by the same 24-ply source prefix.
Exclude from evaluation any family matching any prior corpus-V2 family, or
colliding between fresh validation and test. Preserve exclusions and their
reason; do not add them to training. Also reject duplicate private queries
against previously consumed validation/test. Require at least 96 eligible
independent families per fresh split, with no replacement collection.

The query identity includes the private input and unordered pair of actions,
excluding numeric search scores so a different sampled score cannot defeat the
duplicate check. Exclude whole families for fresh cross-split query collisions
as well. All eligible parents may still be collected and audited, including
sealed evaluation exclusions; excluded outcomes never enter fitting or selection.

Keep the qualified capacity-aware actor, exact two-player controller restore,
128 search iterations, 8,192 tree-node cap, original continuation controller,
20-second diagnostic search allowance, off-clock belief completion and absolute
ply 256 censor limit unchanged. These remain fixed-work diagnostics. The
unchanged strict parent auditor runs under the producing interpreter. Source
and continuation rules, feature privacy, restored follow-ups, completion receipts,
provenance and censoring (at most 2% per split and overall) must pass before fits.
All four validation choices are sealed before test outcomes are read for scoring.

## Qualification, resources and gates

Before collection, qualify objective arithmetic on hand-computable synthetic
paired returns, action permutation/sign behavior, equal cross-arm initialization,
frozen encoder weights, grouped weighting and strict held-out access boundaries.
Qualify partition exclusion with synthetic old/fresh collisions. These checks
run under the compute lock and do not train on real held-out data.

The parent owns source and compute locks. Up to 64 disjoint four-logical-CPU
lanes may collect; at most two free GPUs fit independently. Retain the existing
8 GiB worker/160 GiB aggregate RSS limits, 32 GiB host reserve, 12 GiB disk reserve,
bounded startup semaphore and per-worker watchdogs. Allow six hours total;
record actual utilization and completed work. Prior 768-source/5,352-continuation
collection took 129 minutes, so budget roughly two to three hours for this
collection, with uncertainty from game lengths and exclusions. Do not interfere
with other users' workloads. No arena requests are needed.

For **both** Paired seeds, require on the new test families:

1. At least 3 percentage points over retaining Original, with family-paired
   95% bootstrap lower bound above zero.
2. At least 1 point over its matched Absolute seed, with the paired lower bound
   above zero.
3. Action-gap squared error at most 95% of Absolute's, with paired improvement
   interval lower bound above zero.
4. CPU feature encoding plus inference p95 at most 10 ms per query and 50 ms
   per batch of 32, unchanged finite/private-input and provenance checks.

Use 10,000 family resamples with bootstrap seed 100399001. Preserve repeat
variance, split-half rankings, absolute-value error, all action choices and both
seeds regardless of success. Do not discard high-variance parents or tune a
confidence threshold after seeing outcomes. Test-set results are opened once
after all models are selected, then independently replayed from saved weights.

Any integrity/infra failure stops for review in a new execution version; scientific
failure closes this hypothesis without rerolls. Offline success only permits a
separate private-controller integration qualification and fresh safety/strength
protocol. It never changes defaults, starts automatic strength games, promotes a
checkpoint, or authorizes an upload. Existing full-game advancement standards
remain unchanged.
