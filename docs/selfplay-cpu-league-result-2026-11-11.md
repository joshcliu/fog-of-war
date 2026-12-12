# CPU league continuation — completed November 11

The historical-opponent mixture failed its preregistered generalization gate.
All four training arms and the full 1,024-game held-out evaluation completed;
the independent terminal audit reproduced 20,787 private decision histories,
legal actions and outcomes. There were no infrastructure failures during the
evaluation. These are unclocked neural/rules diagnostics, not arena results.

Each arm continued its frozen recurrent actor/value model for at least 500,000
learner decisions, stopping at the first completed batch crossing the target.
The only experimental difference was the registered 25% historical-neural
opponent mixture. Total training: 2,004,775 decisions in 88,320 complete games.
The fourth arm's original pre-training lock-mode dispatch failure remains
separately recorded; its corrected dispatch changed no model, seed or protocol.

| Final model | Uniform rules | Capture-greedy rules | Its original checkpoint |
|---|---:|---:|---:|
| Seed 1, current self-play | 63/64 | 56/64 | 40/64 |
| Seed 1, league | 64/64 | 41/64 | 34.5/64 |
| Seed 2, current self-play | 62/64 | 45/64 | 44.5/64 |
| Seed 2, league | 64/64 | 45/64 | 49/64 |

Direct league-versus-current scores were **69.5/128 (54.3%)** for seed 1 and
**77/128 (60.2%)** for seed 2. Paired bootstrap intervals were [44.9%, 63.3%]
and [52.3%, 68.0%]. The mean exceeded the 55% diagnostic threshold and both
families exceeded 50%, but seed 1 lost 23.4 percentage points against the
capture-greedy bot, exceeding the allowed five-point regression. The complete
gate therefore failed; selecting only the better seed after seeing these scores
would violate the declared rule.

## What the losses suggest

Against capture-greedy, the seed 1 league model lost 23 games versus eight for
its control. In 22 of those 23 league losses, the terminal attacker was hidden
before the final decision. Seed 2 had 19 losses in each arm; the terminal
attacker was hidden in 17 league losses and 16 control losses. Only one league
loss in seed 1 had no king-safe alternative even on the actual board. Such
truth-only alternatives are not asserted to be identifiable from private history.

This is consistent with opponent-specific learning without reliable general
hidden-threat handling. It does not prove that the mixture caused a particular
tactical weakness, or that RL cannot work. It does show why gains against other
neural snapshots and near-perfect random-opponent scores are insufficient.
The earlier certified-neural 0/24 loss to frozen Mac Misty remains a separate
experiment; it did not test these four new finals.

All checkpoints and negative results are retained. No further RL scale-up,
historical strength screen, checkpoint selection or submission follows this
failed gate. Near-term strength testing returns to the already safety-qualified
Misty controlled-growth, tactical-refresh and combined candidates. A future
learning hypothesis would need independent evidence and a fresh protocol, not a
retuned continuation of this cohort.

Protocol: `benchmarks/plans/sketch5-selfplay-league-cpu-2026-11-11-v1.json`.
Results: `results/sketch5-selfplay-league-cpu-2026-11-11-v1`.
Full passive audit, including concrete private loss examples:
`results/selfplay-cpu-league-terminal-review-2026-11-11.json`.
