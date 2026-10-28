# Next fog evaluator dataset

This is a data-design proposal for the new 72-game cohort (root coverage,
nonterminal value shrinkage by 0.5, and their combination). It does not launch
training or change the playing agent. The immediate deliverable is an immutable
corpus of genuinely reached private histories, followed by a small continuation
pilot. A larger fit on the existing board-feature table is not the proposed next
experiment.

## Evidence and scope

The previous corpus has 208 historical games, with 136 training games and 2,113
training rows. Its extracted features use the played full board and current
visibility, without private history, belief support, or reach weights. Those are
valid inputs for its stated sampled-board heuristic experiment; they do not make
it an information-state model. On the local test set, the pure fog model's log
loss was 0.521169 versus 0.520756 for the nonfog control. The prospective screen
scored 10/24. Enlarging the same fit is therefore not supported by a demonstrated
fog-specific benefit.

There is a concrete obstacle to labeling arbitrary current search leaves:
`native/search.hpp` constructs fresh opponent histories as
`fresh:<generation>:<FEN>`. These are search identities, not genuine observation
histories. Never deserialize that FEN into an opponent's private knowledge or
describe such a leaf as having a replayable opponent history. The current
`Evaluator::children` interface also receives boards and moves, not a genuine
information-state feature object. A history-aware model is not a drop-in change
to the existing 14-feature file.

## Preserve the new cohort without disturbing timed games

The existing referee already saves both players' private observations at each
frame, all played moves, and clocks. Preserve each complete replay, its original
metrics files, configuration, binary/source/engine hashes, and any failure record.
No extra training instrumentation should add work inside the timed screen.

Create derived training records after matches finish, through a separate offline
extractor under the compute slot. For each player, construct the ordered history
from only that player's observation at every received frame and that player's
own moves. Opponent move coordinates are not private inputs. Preserve the full
event stream, including repeated observations; a list of currently visible pieces
is not a substitute for history. Validate observation reconstruction with the
same pinned referee version. Do not include the final terminal frame as a
nonterminal decision row.

For each game, retain at most two decision rows per player: the first available
own turn at or after ply 20 and at or after ply 50. Choose them without inspecting
outcomes or searching for mistakes. A short game simply has fewer rows. Each row
contains parent game/family ID, side, ply, private-history hash and events,
observation, available actions, actual chosen action, relevant predecision agent
metrics, and the frozen continuation policy/budget identity as provenance.
Keep referee truth and eventual outcome in a separate label-side record. Never
join them into feature construction. Feature extraction must stop at the row's
decision boundary.

## Preregistered family split

Before inspecting this cohort's outcomes for model design, assign the 12 balanced
pair ordinals in each candidate's screen to the same logical family across all
three candidates. This conservative family groups both colors and all three
experimental counterparts, even if their integer RNG seeds differ:

| Pair ordinals | Partition | Maximum games | Independent logical families |
| --- | --- | ---: | ---: |
| 1–7 | Training | 42 | 7 |
| 8–9 | Validation | 12 | 2 |
| 10–12 | Internal audit | 18 | 3 |

Resolve these ordinals to exact paths, seeds and hashes from the locked match
plan before extraction. Every row, perspective, augmented record, future action
branch and rollout descending from a parent inherits its family partition.
Do not divide rows or siblings randomly. Repeated/identical trajectories must
remain together or be deduplicated before extraction. If an identical trajectory
crosses partitions, remove its training/validation copies and record the removal;
do not quietly move audit observations into fitting.

These are deliberately few independent families. The internal audit cannot by
itself justify deploying a new evaluator, however many positions are extracted.
These games also serve candidate selection, so their scores are not an untouched
future playing-strength test. Any eventual model requires a new frozen holdout
with at least 24 independent parent seed families, collected after the feature
schema, policy mixture, fit selection, and gates are locked. Existing strength
confirmation seeds must not become training or evaluator-selection data.

## Valid initial features and controls

Begin with a small root information-state predictor, not a replacement for every
sampled search leaf. Its features can include:

- Current own pieces, visible enemy pieces, and the visibility mask, normalized
  to the player's perspective.
- Per-square last observed contents and time since observation; own move and
  capture bookkeeping derived from the private event stream. Do not invent
  persistent identities for indistinguishable enemy pieces.
- Separately audited belief summaries reconstructed from that same private
  history: distinct feasible boards, enemy-king location dispersion, material
  uncertainty, and action-specific immediate king-exposure fractions. Uniform
  feasible-state frequencies must be labeled as such, not called a posterior.
- Existing root action utility as a baseline score, with explicit fallback and
  truncated-belief indicators. An offline replay is a reconstructed belief,
  not the historical live pool or live retained tree; record that distinction.

Do not use the actual hidden board, the opponent's private history, future
observations, game length remaining, final result, player/version identity, or
candidate's eventual ranking as features. Two worlds producing the same allowed
history and action must produce exactly the same features. The other player's
genuine private history is retained only to initialize a fair continuation agent.

Compare equally tuned small ridge models: calibration of the root score alone,
current-observation features, and current observation plus history/belief
summaries. This establishes whether memory or uncertainty adds information.
Use the same feature budget/regularization selection rules and report the
history contribution separately from simple score calibration. No neural model
or model-capacity search is justified by this small corpus.

## What the existing outcomes do and do not label

A final win/draw/loss is one sample under the two historical continuation
policies, their mistakes, clocks and search budgets. It can label a predictive
value at a genuinely reached information state. It is not a Nash value, a
counterfactual action value, or the value of every hidden board compatible with
that state. Many rows from one game repeat the same outcome and are correlated.
Use equal game/family weighting and family-clustered intervals.

In particular, the final result after the chosen action gives no label for an
unchosen action. Do not copy it to all legal actions, to sampled alternate worlds,
or to all search leaves. Retain failures and clock anomalies in the research
corpus; exclude non-game terminal failures from strategic outcome fitting under
a rule fixed before fitting, and report every exclusion. Move-limit truncations
are censored, not draws for model labels. A separate reliability target may use
failures, but must not silently contaminate the strategic target.

## Bounded next continuation pilot

After selecting and freezing the policy to study, use only training-family
parents for the engineering pilot. Select the first eight eligible saved
decision rows in lexicographic parent-ID/ply/side order. At each row branch at
most two actions: the incumbent's selected action and its highest-utility other
legal action, chosen before labels are generated. Use two fresh predeclared
rollout seeds per action: at most 32 full continuations.

Restore both continuation agents from their own genuine private histories and
the actual reached referee state. Advance the chosen branch through the referee
and deliver only the resulting legal private observations. The referee may know
the board; neither agent may receive it. Restoring memory requires a tested
checkpoint or a defined, deterministic replay procedure. A history replay that
rebuilds a different tree is a new continuation policy, not an exact historical
resume. Record it as such and use it consistently in all arms.

Use fixed search rounds with matched pinned policies for the pilot, subject to
the coordinator's explicitly authorized parallel protocol and correctness gate.
The existing fixed-work throughput result alone does not validate all full-game
continuations. Do not run uncalibrated parallel time-budgeted matches. Any
continuation cap produces a censored record; do not bootstrap a final-result
label from Stockfish or pretend an unfinished game drew.

This pilot checks data plumbing, reproducibility, observation isolation, terminal
correctness, cost, and censoring. It is too small for training or a strength claim.
Sampling another hidden board while retaining the original opponent's history
can be inconsistent; that extension is excluded until a joint-history-consistent
sampling method exists. Genuine search-leaf training remains a later study.

## Gate before fitting and before a model screen

The pilot must preserve hashes, produce no impossible history or feature/truth
leakage, and reproduce fixed-work prefixes across admitted execution lanes.
Audit identical-information inputs explicitly. Log every failed or censored
attempt; do not replace inconvenient outcomes with fresh seeds. If these checks
fail, fix collection and declare a new pilot before scaling.

For a later adequately sized model study, freeze the family splits and one
hyperparameter grid before fitting. Require held-out family-weighted log loss
to improve both calibrated-score and current-observation controls, with paired
95% family-bootstrap intervals entirely favoring the history model. Require
noninferior Brier score and no greater than 0.01 log-loss deterioration in each
predeclared color/phase/policy stratum with sufficient independent coverage.
Empty or undersized strata are inconclusive, not passes. Failure or an
inconclusive interval blocks an evaluator match screen; it does not justify
trying more models on the same holdout.

Only a model passing offline, protocol-invariance and matched runtime checks may
enter a fresh 24-game 180+2 screen. Keep the established advancement threshold
of at least 15 points with no candidate forfeits, followed by independent
confirmation and opponent checks. The current 72-game source corpus cannot
also supply those future strength-test games.
