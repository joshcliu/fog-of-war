# Explicit last sightings for neural belief prediction

This tests whether a private spatial record makes hidden-piece inference easier
than asking a small recurrent network to retain everything implicitly. It is a
separate representation experiment, not an update to the live Sketch5 PPO cohort.

The preceding [recurrent-memory probe](selfplay-belief-memory-2026-11-11.md)
failed its prediction gates. In particular, history improved test loss on recently
hidden squares by only 0.72%. Its checkpoints and negative result are preserved.

## Registered comparison

[Protocol](../benchmarks/plans/local-selfplay-sighting-belief-2026-11-11-v1.json),
SHA-256 `99c89f33b77cf36e56435b22d06548437be086b98d10607f68149ffdf1f96060`,
was registered before collection. Both models have the same CNN, recurrent
memory, decoder, initial tensors, parameter count, minibatch order and eight-epoch
training budget. The only input difference is nine extra channels:

- The candidate receives each square's last observed enemy piece type or absence
  of an enemy, an explicit never-observed category, and observation age.
- The control receives nine zeros. It still receives its full private observation
  history through recurrent memory; it is not a memory-reset control.

A visible square overwrites its record. A hidden square retains the old record
and increments its age, clipped at 64 private events. This is stale evidence,
not a statement that the piece remains there. No movement inference, hidden-board
access, hard pruning or legal-board sampling is included.

The frozen playing actor generates 1,024 training, 256 validation and 256 test
games, half against itself and half against its frozen warm start, with balanced
colors. All game seeds are fresh: 81000001–81001536. Entire games belong to one
split. Referee boards produce supervised targets only after collection; neither
the acting policies nor the belief model receive them as inputs.

The fixed final models must improve hidden-square log loss at least 5% against
both the control and a training-only positional prior, Brier score at least 2%
against the control, and recently hidden-square log loss at least 2% against the
control, on both validation and test. No epoch selection or held-out retuning.

## Execution and interpretation

Local execution uses one CPU Torch thread, a 20-minute wall budget, a 4 GB RSS
guard and the compute lock. Eighteen contracts passed before dispatch. The job
was process-verified live, with no duplicate output or job. Remote sources were
not uploaded or changed.

The independent terminal reviewer will reconstruct every private sighting record,
replay all actor behavior and targets, verify source/model hashes, and recompute
held-out predictions and losses. Success would support a separate structured
belief experiment. It would not establish valid joint boards, useful search,
stronger gameplay or leaderboard readiness. No playing policy is exported by
this probe.

## Completed result

The job finished in 174.97 seconds, with 748,994,560 bytes peak RSS, no execution
failure and 1,024 optimizer steps for each model. Both held-out gates passed.

| Metric improvement over matched recurrent control | Validation | Test |
| --- | ---: | ---: |
| Hidden-square log loss | 8.82% | 8.94% |
| Hidden-square Brier score | 8.98% | 9.13% |
| Recently hidden-square log loss | 11.60% | 12.98% |
| Hidden-square log loss versus training-only prior | 14.49% | 13.17% |

The [independent review](../results/selfplay-sighting-belief-terminal-review-2026-11-11.json)
passed all 28 pins and reconstructed 4,503,040 square-event cache records across
all 1,536 games. It replayed behavior, targets and both final models' held-out
predictions with zero prediction error. It does not retrain the optimizers.

The final sighting predictor has SHA-256
`d966812f7c9dcc85a5ae7255be35eb69fc4c796f653c9d5483cf7701a2ca512a`;
the control is
`7584409885791610c9337cb3dff36b075ddb8140134838db45f2ac1991e0df9a`.
They are belief predictors, not playing-policy checkpoints.

## Tactical limitations

[Passive failure analysis](../results/selfplay-sighting-belief-failure-analysis-2026-11-11.json)
shows lower class-conditional log loss than the control for every piece type,
so the gain is not solely improved empty-square prediction. Nevertheless, on the
89 actual hidden fatal attackers in test games, the candidate assigned a mean
1.98% probability to the correct type at the attack square, versus 1.85% for the
control and 2.75% for the positional prior. Median square rank improved from 24
to 17, but this remains inadequate evidence for deploying a tactical guard.
These selected losing positions are descriptive, not a calibration sample.

In test game 81001291 as White, the queen was seen on c5 one ply before it moved
unseen to c1. The policy played d5c7 while its king on e1 was attacked. The
sighting model gave queen-on-c1 only 0.044% probability, worse than the control's
0.067%; its record of the queen on c5 does not itself propagate possible moves.
The association between the earlier queen and the attacker uses referee truth
afterward, not information supplied to either model.

One passive analysis invocation failed before loading data because the repository
Python lacked NumPy. It created no result; rerunning the read-only analysis in
the already qualified probe environment succeeded. Neither collection nor model
training was repeated.

The next bounded architectural question is whether giving the same stale spatial
record directly to a PPO playing policy improves decisions. An opt-in policy
adapter is being qualified separately, with zero-initialized extra input weights
so its initial policy matches the frozen parent. This does not reuse the belief
predictor as a safety override or claim a search implementation.
