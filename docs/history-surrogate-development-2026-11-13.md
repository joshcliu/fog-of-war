# Cheap private-history guidance: exact-potential distillation

**Closed November 13, 23:21 UTC: offline gate failed.** V3 finished cleanly;
both models were fast enough but insufficiently accurate. Independent closed
artifact review passed. No conditional sampler, playing games or integration ran.

This is an inference-component experiment, not a playing checkpoint. The
selected release is unchanged. The study does not run games or authorize an
upload. Its purpose is to test one cost bottleneck found in the previous
[exact bridge experiment](history-bridge-development-2026-11-13.md).

## Research rationale

[SIXO](https://proceedings.neurips.cc/paper_files/paper/2022/file/fddc79681b2df2734c01444f9bc2a17e-Paper-Conference.pdf)
shows why better proposals alone can be insufficient: intermediate resampling
can discard histories that explain later observations. Positive twisting
potentials can guide both proposals and survival, with corrections preserving
the desired final target. This is a general inference result, not a demonstrated
Fog of War champion. Our experiment adapts that principle; it does not reproduce
SIXO's density-ratio training or its full smoothing model.

Our exact finite-window implementation preserved the target and passed mechanics,
but completed only 16/120 queries within three seconds against 60/120 for uniform
control. One successful recovery took 9.6 seconds and left one distinct history
copied 64 times. That motivates a cost experiment before expanding the horizon.

The new model approximates the **same** one-hidden-action likelihood plus adjacent
known own actions. It sees a hypothetical board and a short context taken wholly
from the private transcript already available at query time. A small context
encoder runs once per query; cheap batched heads score candidate histories.
Rules and observation consistency remain exact. Positive scores cannot declare
a board legal or prune it categorically. Corrected intermediate weights and an
endpoint potential of one retain the uniform-legal-opponent history target.
This is not a claim to model the real opponent's policy accurately.

This component fits a larger design suggested by
[Learned Belief Search](https://arxiv.org/html/2106.09086v1) and
[Ataraxos](https://arxiv.org/html/2511.07312v2): compatible histories provide
complete simulated states **and both players' separate private memories**;
private policies then generate continuations, with values describing those same
policies. Learning a useful sampler alone does not establish that the eventual
action selector is strong.

## Frozen study

Current protocol:
`benchmarks/plans/sketch5-history-surrogate-2026-11-13-v3.json`.
Runner: `benchmarks/history_particles/surrogate_study.py`.
Job/output: `sketch5-history-surrogate-2026-11-13-v3`.
Exact status: `scripts/remote_history_surrogate_status.py --id JOB`.

- Cached replays require both teams in the frozen top 20. All 3,614 input hashes
  passed the local input-only check. Selection has 1,464 eligible game families;
  20 previously consumed history families and their grouped relatives are excluded.
- One game per family: 128 training, 24 validation, 24 test, and 12 additional
  inference families. Full/prefix-24 duplicates and adjacent 30-minute versioned
  matchups are grouped. The selected games span 94 versioned matchups. No outcomes
  are used. This is a new-component split, not a universal never-inspected archive.
- Offline labels use replayed actual prefixes and compatible alternative hidden
  moves. Referee truth supplies offline teacher examples; it never enters a live
  actor's query. Native/Python teacher parity is checked systematically.
- Two fixed model seeds, 24 epochs each, selection by grouped validation error.
  Both seeds must pass test prediction and CPU-cost gates. No passing-seed selection.
- Collection and inference use 32 pinned CPU lanes. Training uses two GPUs, in a
  separate phase. Source/compute locks, 64 GiB aggregate memory and one-hour wall
  limits remain active. Query timing includes cold context preparation.
- Only after both offline gates pass: 72 held-out inference queries, four arms
  (uniform, exact twisting, two learned potentials), 64 particles and three seconds.
  Both learned arms must improve complete queries and hidden-square predictions,
  including late positions and a positive paired-family confidence interval.

A pass permits a separate integration study. It does not qualify an arena bot.
The closed-evidence reviewer independently checks splits, source/artifact hashes,
saved labels, prediction metrics, selected epochs, cost arithmetic and, when
applicable, sampled paths and endpoint metrics. It performs no refit or trace rerun.

## Setup failures retained

V1 passed its initial mechanics but stopped before selecting games: Sketch5's
Python 3.10 rejected the arena's nanosecond ISO timestamp. Its failure and source
archive are preserved. The archive SHA256 is
`e2e81699d5a0ef0694f83f7d62f9ae6dc3fc069a9cbae760f1218e34a065770b`.

V2 passed the timestamp regressions, then stopped before data collection because
the remote cache contained only some manifest replays. V3 pins and transfers the
complete eligible archive. It uses fresh seeds/output, identical model and gates,
and passed a locked input-only selection preflight. No model was trained and no
scientific gate was evaluated in V1 or V2. Both failures remain failures.

## Limits to inspect after completion

Training alternatives branch from actual prefixes, whereas a running sampler
also visits prefixes containing several hypothetical deviations. The model's
score may therefore degrade on its own generated distribution. Training covers
prefixes from ply four and query endpoints at 48; evaluation also asks for shorter
queries and scores early prefixes. Neither extrapolation is hidden or repaired
after inspecting test results. A positive floor preserves mathematical support,
not guaranteed finite-particle coverage. Record distinct histories and ancestry,
not only particle count or post-resampling effective sample size.

Do not expand the horizon or change the target opponent simultaneously in this
study. If the cheap surrogate fails, preserve the result and identify whether
prediction, runtime, distribution shift or inference quality failed before
registering another hypothesis.

## Completed result

V3 collected 61,843 labeled examples from 176 games: 44,409 training, 8,880
validation and 8,554 test rows. Both GPU fits completed their fixed 24 epochs.
Total supervisor runtime was 116.9 seconds with peak aggregate RSS 15.44 GB.
Exact supervisor2917327 was verified absent at23:21:00UTC.

| Test / gate | Seed 2111169001 | Seed 2111169002 |
| --- | ---: | ---: |
| Grouped log-potential MSE | 0.9133 | 0.9992 |
| Constant baseline MSE | 2.2668 | 2.2668 |
| MSE reduction | 59.71% | 55.92% |
| Grouped absolute log error; required ≤0.5 | **0.6911** | **0.7045** |
| Zero-likelihood subset absolute log error | 1.2027 | 1.3447 |
| Positive-likelihood subset absolute log error | 0.6030 | 0.6001 |
| Median CPU batch speedup; required ≥4× | 18.68× | 19.58× |
| Complete offline gate | **Fail** | **Fail** |

The cost comparison includes query context initialization but scores stored
candidate batches. It is not end-to-end sampler speedup or game strength.
The offline gate therefore skipped all 72 conditional inference queries; these
inference families remain untested by this model. Do not claim improved coverage,
less exhaustion or a stronger bot from the prediction gains.

The independent review is
`results/local-history-surrogate-review-2026-11-13-v1/review.json`. It passed
3,770 input pins, all 61,843 saved label records, split agreement, checkpoint and
selected-epoch checks, independent metric/gate arithmetic and CPU parity/cost
records. The original Linux export checked 722 exact teacher values with its
independent Python enumerator. No fitting or sampling was repeated by the reviewer.

## Interpretation and bounded next hypothesis

The current network is deliberately cheap: context-dependent square/token
coefficients are summed into only eight candidate features before a small head.
It has no convolution or attention over the hypothetical board itself. Thus
relations among hypothesized pieces and blockers must survive that compressed
sum. This is a plausible representation bottleneck, **not a proven cause** of
the failed gate. Prediction errors are largest in the teacher's zero-likelihood
subset, where an incorrect score could favor a history that soon contradicts
the transcript.

The training curves do not justify a confident claim that longer training alone
will fix it. Seed1's training MSE fell from0.8987 at epoch8 to0.4826 at24 while
validation improved only from1.0237 to0.8575; its selected epoch was23. Seed2
selected24 but also has a train/validation gap. Preserve those curves and avoid
extending the existing fits after inspecting test results.

Next bounded design: compare this compact additive candidate representation
with a small spatial head that jointly processes the hypothetical board and
private context. Keep the teacher, finite horizon, positive floor, probability
target and total inference budget fixed. Retrain both controls and candidates
with two seeds on newly grouped data; measure accuracy **and** cold CPU cost.
The observed 18–20× batch margin motivates spending some compute on piece
interactions, but does not guarantee a win. Require the unchanged offline gate
before separate inference and playing tests. This is a design recommendation;
no successor protocol, seeds or job are registered here.
