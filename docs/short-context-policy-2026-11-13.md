# Short-context private policy: memory and spatial capacity

Protocol: `benchmarks/plans/sketch5-short-context-policy-2026-11-13-v1.json`.
Registered before export, contracts or fitting. The previous restricted-policy
experiment remains failed; its models are not reused here.

## Why this experiment

The last ablation removed both the previous own action and clock, and lost
expert-action prediction accuracy. It did not establish which input mattered.
The current small CNN also has only two local convolution layers before a
compressed global summary. This study tests whether a policy with explicit
short memory and direct relations between distant squares is a better foundation
for private-information rollouts.

The experiment is a two-by-two factorial, with two new seeds in every cell:

| Architecture | Clock present | Clock omitted |
| --- | --- | --- |
| Existing small CNN | Matched control | Isolates clock removal |
| Three attention blocks, width 96, four heads | Isolates architecture | Predeclared candidate |

Every arm retains the previous own move. All see only current private view,
legal actions, own rights, available en-passant, public ply and that last move;
the clock-present arms additionally see their own clock. No hidden board,
opponent view, remembered hidden pieces or recurrent state enters any model.
An explicit mask applies the same clock restriction in training and inference.
Strict schema and gradient tests check that this restriction holds.

## Evidence and compute controls

The cached both-top-20 corpus supplies 384 training, 48 validation and 48 test
families. Excluded are all related families from 1,372 prior teacher/history/
restricted-policy selected games. Complete or 24-ply overlapping trajectories
and nearby versioned matchups are grouped before selection. Both sides teach
the canonical private actor; outcomes do not choose examples or splits.

Each fit receives 40 epochs with the same optimizer, batch size and legal-action
probability floor. Validation loss selects epochs before any test predictions.
All eight fits complete before comparison. Export uses 32 pinned CPU lanes;
fits run in two waves of four fresh processes, one GPU each. Fresh processes
prevent CUDA visibility from silently retaining a previous worker's device.
The parent holds source/compute locks and a 64 GiB aggregate memory watchdog.

Only attention without clock can advance. Both seeds must meet the earlier
absolute competence threshold, be noninferior to attention with clock, improve
loss at least 5% over small without clock with positive paired 95% evidence,
and satisfy CPU latency limits. Requirements apply overall and after ply 24.
A pass permits a separately registered rollout/context diagnostic, not a release.
There are no automatic playing games or default changes in this study.

The frozen source already generates labels for opponent successor moves, then
discards them when retaining packed boards. A future short-memory belief
interface could retain those labels. It must preserve distinctions between
different last moves reaching the same board, explicitly define their sampling
weights and carry sufficient repetition/rule state. This implementation has not
yet been made; a trained policy does not by itself resolve those interfaces.

## Completed result

The study finished on Sketch5 at 00:28 UTC November 14, in 324.6 seconds.
Supervisor 3018330 was verified absent after completion. All eight 40-epoch fits
finished; no stage was rerun. Training used 37,086 decisions, validation 4,400
and test 5,324, from the declared 384/48/48 disjoint families. Peak aggregate
RSS was 15.40 GB. Four GPU workers ran concurrently in each of two waves.

| Arm | Overall expert top-three agreement, seeds 1 / 2 | After ply 24, seeds 1 / 2 |
| --- | --- | --- |
| Small, clock present | 50.33% / 50.82% | 44.60% / 45.79% |
| Small, clock omitted | 50.23% / 50.40% | 44.81% / 44.72% |
| Attention, clock present | 48.66% / 48.41% | 42.65% / 42.55% |
| Attention, clock omitted | 49.64% / 47.51% | 44.41% / 41.46% |

Clock removal passes noninferiority for both architectures and seeds, overall
and after ply 24. That supports the narrower interface choice of retaining the
last own move without requiring the clock. It does not establish equality of
playing strength or prove that last-move removal alone caused the previous
ablation's regression; the earlier experiment used different game families.

The attention candidate fails the architecture and absolute competence gates.
Against small-short, its overall negative log-likelihood is **2.29% / 4.18%
worse**, and post-opening loss is **3.00% / 4.13% worse**. Every paired 95%
interval for the attention-minus-small gain is negative. Neither attention
seed reaches the declared 60% top-three agreement threshold. This threshold is
an admission choice, not a theorem equating imitation accuracy with strength.

CPU latency passes: attention-short p95 full encode plus inference is
2.44–2.47 ms for one position and 39.20–39.24 ms for 32 positions. Small-short
costs about 1.03–1.04 ms and 17.46–17.47 ms respectively. Attention has 263,293
parameters versus 40,937; its validation-selected epochs are 9–13, whereas the
small models select epochs 36–40. Attention validation loss worsens substantially
after its early minimum. This is consistent with poor generalization in this
training regime; it does not rule out attention with different data/training.

## Independent audit and private examples

The closed audit passed: 3,806 source/input pins, 1,632 artifact pins, all 46,810
exported rows, 320 checkpoint hashes and 128 cross-platform prediction checks.
It recomputed split integrity, epoch selection, group-weighted scores, paired
bootstrap intervals and latency gates independently. Privacy and CPU/CUDA
contracts also passed. No infrastructure, provenance or illegal-output failure
occurred. Audit: `results/local-short-context-policy-review-2026-11-13-v1/review.json`.

Post-hoc inspection selected large sealed-prediction disagreements in both
directions, without running counterfactual games. In
[fkdnkpk1](https://www.mit.edu/~6.7980/fow/?tab=arena&game=fkdnkpk1), White at
ply 30 sees a knight on f5. Both small models rank the recorded B d3xf5 first,
giving it 46–59% probability; attention gives it about 2% and prefers h5h6.
Conversely, in
[x90p38so](https://www.mit.edu/~6.7980/fow/?tab=arena&game=x90p38so), White at
ply 36 sees a knight on f6. Attention ranks the recorded B b2xf6 first, while
small prefers g3f4. These examples show differing capture priorities, not proof
that either recorded move wins or that every imitation disagreement is a blunder.
Both directions and exact private views are preserved in
`results/context-policy-private-disagreements-20261113-v1.json`.

## Decision and next question

**Closed; offline gate failed. Zero rollout or playing games.** No model is
selected for integration, no automatic continuation launches, and the frozen
submission remains byte-identical. The compact no-clock interface is reusable
research evidence; the current weights are not a qualified rollout policy.

Do not respond by extending these fits, choosing the favorable seed or lowering
the gate. The larger research question remains policy-conditioned simulation.
Before another capacity sweep, qualify a small end-to-end rollout interface on
exactly enumerable private-information cases, with fixed continuation policies
and exact returns. This can test whether sampled private rollouts rank actions
correctly without assuming that expert move imitation already gives good value
estimates. A future protocol needs fresh cases/seeds and must keep this diagnostic
separate from playing strength; no successor job is registered here.
