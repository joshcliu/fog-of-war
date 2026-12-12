# Spatial history-potential comparison

**Closed November13,23:34UTC: offline gate failed for both spatial models.**
All four fits and CPU checks completed cleanly. Independent closed review passed.
No conditional inference, playing games or checkpoint integration ran.

This study tests whether candidate-piece interactions improve the accuracy/cost
tradeoff of the [previous learned potential](history-surrogate-development-2026-11-13.md).
It does not change the playing bot, target opponent policy, short teacher horizon,
exact legality checks, positive potential floor or final-target correction.

The previous models were 18–20× faster in a CPU batch benchmark, but missed their
absolute prediction-error gate. Their candidate representation summed square/token
coefficients into eight values. That makes richer piece/blocker relationships a
plausible missing feature; this study tests the hypothesis rather than asserting it.

Protocol: `benchmarks/plans/sketch5-history-spatial-2026-11-13-v1.json`.
Job/output: `sketch5-history-spatial-2026-11-13-v1`.
Status: `scripts/remote_history_spatial_status.py --id JOB`.
Runner: `benchmarks/history_particles/spatial_study.py`.

## Matched comparison

Both additive controls and spatial candidates train from scratch with the same
two seed IDs, data, 24 epochs, optimizer and validation-based checkpoint selection.
There is no equal-parameter or equal-FLOP claim. All four fits run concurrently on
four GPUs, with 32 pinned CPU lanes for separate collection and evaluation phases.
Source and compute locks, one-thread math libraries, a 64 GiB aggregate memory
limit and a one-hour wall limit remain in force. GPU training and CPU sampling
are separate phases; all query timing charges cold context preparation.

The spatial model retains the context encoder, embeds each hypothetical piece,
then combines both on the board. Three convolutions with dilation1/2/4 allow
candidate interactions across the board before mean/max pooling and a small
score head. Its positive score guides proposals and resampling only. Exact rules
alone determine whether a history is compatible. An explicit regression asserts
that guided sampling uses the corrected twisted weights, not proposal-only mode.

The cache is the frozen collection of 3,614 games in which both teams qualified
for the saved top-20 filter. Exclude all208families previously selected for the
history/surrogate work, including the prior unexecuted inference split, and their
grouped relatives. The local input check found1,276eligible families and selected
188new families:128training/24validation/24test/12inference. Game-family grouping
uses full and prefix24 duplicate histories plus adjacent30-minute versioned
matchups. No outcome filters. It is a fresh split for this component, not a claim
that every underlying replay has never appeared anywhere in the repository.

Offline teacher examples and exact checks are unchanged: reconstruct actual
prefixes, branch through compatible alternative hidden moves and known own
actions, and label the same short-window likelihood. Truth is offline teacher
data, not input to a live actor. Generated-path distribution shift remains a risk.

## Decisions fixed before testing

Each spatial seed must pass the previous absolute gate: grouped test MSE at most
75% of the constant baseline, mean absolute log error at most0.5, no zero/positive
subset MSE regression, and median cold CPU batch speed at least4× exact scoring.
It must additionally reduce MSE at least10% versus its freshly trained additive
control. Both seeds must pass; no passing-seed selection.

Only then run72reserved queries, both perspectives at16/32/48plies, comparing
uniform, exact twisting, two additive and two spatial models. Additive models are
diagnostic controls even if they miss their own admission gate. Every arm gets
64particles and3seconds including initialization, matched RNG seeds and cyclic
order. All outputs are sealed before truth-based metrics. Both spatial models
must pass the established completion, late-query, Brier and paired-family interval
gates versus uniform, and not regress on completion or Brier versus their paired
additive control. A pass allows a separate integration protocol, not an upload.

Independent default-off, interruption/resumption, exact path, importance-weight
and full-model proposal checks precede collection. A separate closed-artifact
review recomputes the saved-data metrics and decisions without training again.
Stop and preserve evidence on runtime/provenance/integrity failures. No seed or
trace rerolls, default changes or playing games are part of this component study.

## Completed results

The job exported62,041labels from176games:45,519training,8,344validation and
8,178test rows. Four GPU fits each completed24epochs. Total supervisor runtime
was121.9seconds, peak aggregate RSS15.44GB. Exact supervisor2932335 was verified
absent23:32:07UTC. No runtime, provenance, legality or deadline failure occurred.

| Architecture / seed | Test MSE | Test mean absolute log error | CPU batch speedup vs exact | Offline admission |
| --- | ---: | ---: | ---: | --- |
| Additive /2111182001 | 0.8295 | 0.6480 | 16.96× | Diagnostic control; absolute accuracy failed |
| Additive /2111182002 | 0.8000 | 0.6476 | 18.73× | Diagnostic control; absolute accuracy failed |
| Spatial /2111182001 | 1.3455 | 0.8879 | 6.02× | **Fail** |
| Spatial /2111182002 | 1.5925 | 0.9703 | 7.38× | **Fail** |

Constant-baseline MSE is2.2227. Both spatial models passed the4×CPU cost floor,
but failed the≤0.5absolute-error gate and regressed versus paired controls by
62.2%/99.1%MSE. They therefore did not run any of the72conditional inference
queries. Batch speed is not end-to-end inference speed or playing strength.

The independent review at
`results/local-history-spatial-review-2026-11-13-v1/review.json` passed3,780input
pins,62,041saved label records, split agreement, all four checkpoint/epoch
selections, independent score/gate arithmetic and CPU parity/cost records.
The original Linux export also passed727native/Python exact-teacher checks.
No fitting or inference was rerun for that review. All sources and failures from
earlier studies remain preserved; release SHA256 stays
`55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d`.

## What changes next

Spatial seed1's training MSE fell0.8528→0.4388 betweenepochs8and24 while validation
MSE worsened1.4367→1.5607; its selected checkpoint wasepoch7. Seed2's training
MSE fell1.0018→0.4450 while validation ended at1.4579 versus1.3967 at8. These
curves support a generalization problem in this design, not a recommendation to
extend the same fits after observing test scores. They do not prove that all
spatial architectures or learned potentials are unsuitable.

Code inspection identified a different bounded cost hypothesis. In
`research/history_bridge.py`, `_likelihood` asks `NativeRules.expand` to construct
all child records even when the next action is a known own intervention. In
`benchmarks/history_particles/native_kernel_v2.cpp`, each child record includes
serialized FEN and both players' views. The potential ultimately needs only a
count of compatible actions and terminal/repetition checks. These are avoidable
calculations and transfers; their share of actual runtime has not been measured.

Next design: an isolated native **likelihood-count interface** that directly
applies a recorded own move and counts hidden successors matching the required
private observations, without materializing unrelated child records or the
other player's view. Preserve the exact finite-window teacher, repetition keys,
terminal semantics, uniform-action denominator and potential correction.
Require exhaustive/synthetic and replay-based parity against the existing
Python and native-expanded paths, including castling, en passant, promotions,
repetition, terminal endpoints and interrupted/resumed inference. Then compare
equal-work cost and equal-clock reconstruction before any playing integration.
No speedup is claimed, and no successor protocol or job is registered yet.

This changes implementation cost rather than replacing exact rules with another
neural approximation. The negative neural result remains closed and must not be
rerolled or quietly admitted to the bot.
