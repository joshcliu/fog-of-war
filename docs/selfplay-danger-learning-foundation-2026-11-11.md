# Foundation for learning action-conditioned danger

The neural [loss review](selfplay-hidden-losses-2026-11-11.md) found both visible
tactical mistakes and hidden threats. A possible next architecture experiment is
an auxiliary prediction task: given the same private history and a candidate
move, predict whether that move leaves our king capturable. Gradients could help
the policy learn useful features even when its sampled move did not end the
game. This is an untested learning hypothesis, not a new action filter.

The current CPU opponent-pool cohort remains unchanged. The initial work below
was simulator-only annotation. A later, separately registered local frozen-head
probe is recorded at the end of this document; it failed its prediction gate
and produced no new playing policy.

## Relevant primary research

[Jaderberg et al., UNREAL](https://arxiv.org/html/1611.05397v1) train auxiliary
prediction/control tasks that share representations with a recurrent RL agent.
The auxiliary policies are not directly used to choose the agent's actions.
That motivates testing an additional learning signal, but our proposed target
differs: it uses simulator state during training to label counterfactual moves.
UNREAL itself does not require that extra hidden-state supervision. Its results
are not evidence of a Fog of War improvement.

[Allen et al., NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/hash/73073ccb3bc559fd001e66b9079d6d5e-Abstract-Conference.html)
study a discrepancy between value estimates with different TD-lambda settings
as a signal for learning memory under partial observability. This is a separate
possible approach to memory. It has not been implemented or combined with the
danger idea; the proposed next experiment should isolate one change.

## Target implementation and contracts

`benchmarks/selfplay_foundation/danger_targets.py` accepts a course referee board
and the caller's complete legal action list. For each action it copies the board,
applies the move, and labels whether the mover's king is capturable under the
official rules. It preserves action order and rejects missing/duplicate actions.
It does not modify the live board. Draw rules and material values are not labels.

Eight local contracts passed under the compute lock. They cover observed pawn
threats and escapes, legal castling through an attacked square, castling into a
fatal attack, pinned en passant, every underpromotion, state preservation,
action alignment, and parity with the referee's terminal rule.

One contract constructs **identical private observations and action sets with
opposite labels** for the same action, depending on a hidden knight's location.
This proves that the current snapshot alone cannot determine the label; it
does not prove that the two fixture boards share an entire reachable private
history. A future head should use history to reduce uncertainty without being
given the true board. Referee state must remain exclusively on the
training-target side of the interface.

## Completed passive annotation probe

Protocol: `benchmarks/plans/local-selfplay-danger-labels-2026-11-11-v1.json`.
Output: `results/local-selfplay-danger-labels-2026-11-11-v1`.
The original eight contracts were completed before registering this separate
annotation probe and are identified as preliminary correctness checks.

The probe covered all **384 existing games and 6,730 private decisions**, with:

- **191,920** candidate-action labels, all checked against the official referee;
- **7,727** immediate-loss labels and **184,193** non-immediate-loss labels;
- **1,287 decisions (19.1%)** offering both immediately losing and non-losing
  actions in the actual state;
- **80** chosen immediate-loss actions, **78** with an alternative that avoided
  immediate loss in referee truth; two positions where every legal move lost;
- complete private/referee legal-action agreement and unchanged replay inputs.

Generating labels took **0.82 seconds total**, approximately **0.122 ms per
decision** on this Mac. The entire probe, including independent referee checks
and evidence validation, took 12.03 seconds. This is local annotation cost, not
Sketch5 throughput or whole-training overhead. No policy/optimizer ran, and the
live remote training source pins remained unchanged.

Only **4.03%** of action labels were positive. An always-safe classifier would
therefore obtain nearly 96% action accuracy while missing every hazard. Future
validation must use calibration/proper prediction losses, positive-class
performance, and decision-level action ranking rather than accuracy alone.

The 384 games were already inspected for design and are now development
diagnostics for this idea. They must not be reused as the held-out evidence for
a trained danger head. Existing rule/head-to-head scores have not changed.

## Conditions before testing a learned variant

After the opponent-pool comparison completes, choose a fixed base according to
its declared rule. A separate protocol would need fresh authentic histories,
game-grouped training/validation/test partitions, fixed target/loss definitions,
and a verified private-only model interface. A zero auxiliary coefficient must
preserve the base policy; the learned head must not secretly become a hard guard.

The proposed isolated mechanism is to add a prediction head to the policy's
private recurrent/action representation and backpropagate its training loss
alongside PPO. At inference, the policy would still select moves through its
normal actor. Both treatment and control must receive equal game/decision
budgets, with extra computation reported. Simulator labels from counterfactual
actions are additional supervision, not extra on-policy transitions.

Offline prediction gains and successful target generation would not establish
playing strength. Complete held-out games against neural and frozen historical
opponents, then the established clocked screen/confirmation process, are still
required. The initial annotation protocol did not authorize a full learning trial.

[Probe result](../results/local-selfplay-danger-labels-2026-11-11-v1/gate.json)
contains counts, per-group timing and resource identity. Per-decision records
retain private-history digests for traceability without providing truth as actor
input. All 14 pinned inputs were rechecked after completion.

## Optional auxiliary learner implemented, current learner untouched

`research/selfplay/danger_learning.py` adds an independent prediction head and
an opt-in joint PPO update. The head reads shared private recurrent/action
features. Unweighted binary cross-entropy averages legal actions within each
decision and then decisions; there is no class oversampling or inference-time
action guard. The zero-coefficient path calls the original PPO update exactly.
The normal actor checkpoint remains deployable with its existing format and
contains no auxiliary head. No current training runner imports this module.

Eleven local mechanism contracts passed, covering exact disabled-update and
optimizer parity, target independence of actor outputs, full private-history
gradients, legal-action alignment, padding, joint update/early-KL stop, unchanged
deployment format, a reachable mixed-danger fixture and two complete on-policy
collection fixtures. These tests are not playing-strength trials. Initial
ten-contract evidence is also preserved; the later fixture explicitly includes
both losing and non-losing moves instead of an all-losing terminal position.

## Fresh frozen-head probe: failed prediction gate

Protocol: `benchmarks/plans/local-selfplay-danger-head-2026-11-11-v1.json`, SHA256
`a8fb374a69e48c0093bdfc962c54a359cabe480b7603703d9589b5b2389e91f6`.
Output: `results/local-selfplay-danger-head-2026-11-11-v1`.
This deliberately local CPU experiment freezes the completed earlier neural
continuation and fits only the unused head. It does not select a base for the
running Sketch5 comparison or modify any playing model.

It collected 512 fresh complete games, split by whole game into 256 training,
128 validation and 128 test games. Half the opponents were the frozen actor
itself and half its original neural warm start, with balanced colors. There were
11,717 private decisions and 327,759 legal-action labels. Only the head received
ten fixed epochs/460 Adam updates on 5,857 training decisions. Validation selected
no weights or hyperparameters. The baseline is the training-set constant danger
rate, averaged with the same per-decision weighting as the loss.

| Held-out split | Log-loss improvement | Brier improvement | Within-position ranking AUC | Gate |
| --- | ---: | ---: | ---: | --- |
| Validation | 3.08% | 0.58% | 0.768 | Failed |
| Test | 2.92% | 1.24% | 0.780 | Failed |

Both splits required at least 10% log-loss improvement, 2% Brier improvement,
0.65 ranking AUC, 100 positive labels and 100 mixed-danger decisions. Sample
coverage and ranking passed, but the prediction-loss requirements did not.
The execution completed without failed games; all 19 preflight contracts passed.
Total probe time was 25.50 seconds, peak RSS about 579 MB on this Mac. These
numbers are not Sketch5 throughput measurements.

The independent terminal review recomputed all private histories, behavior
probabilities, cached private representations, simulator labels and held-out
predictions. All 27 input pins passed, and maximum prediction discrepancy was
zero. The first audit invocation failed because its local loop variable shadowed
the split specification; the log is retained and the auditor was corrected.
No game, fitting stage or test seed was repeated. Integrity passes; the scientific
prediction gate still fails.

The head distinguishes relative danger among some actions better than it predicts
absolute danger across positions. That is descriptive evidence, not proof of
safe action selection or an improved bot. This frozen-feature test also does not
test whether joint auxiliary gradients would improve the representation. Preserve
the failure, keep this head out of the playing bot, and do not tune it on these
held-out games. Any successor needs a distinct hypothesis and fresh test data.

[Independent completion review](../results/selfplay-danger-head-terminal-review-2026-11-11.json).

## Failure diagnosis: the head is weaker than the actor at escaping visible attacks

Post-hoc analysis preserved the failed gate and used no new games or neural
updates. Of 4,089 positive test labels, 2,477 were provable from the current
private view and the proposed own move. The head assigned 2,230 of these less
than 10% danger; its mean was only 5.23%. Hidden uncertainty cannot explain those
particular prediction failures. Uncertified cases may still be inferable from
history, so this analysis does not estimate an irreducible error rate.

A simple moving-piece-type frequency comparator, fitted only on training labels,
reached test within-position AUC 0.728 versus the head's 0.780. Comparing actions
of the same piece type reduced the head's AUC to 0.632. This suggests some of its
ranking signal is a broad movement prior. It is a post-hoc diagnostic, not a
new treatment or proof of the complete mechanism.

| Test decision context | Decisions | Actual actor immediate losses | Hypothetical minimum-danger choice losses |
| --- | ---: | ---: | ---: |
| No existing attack, an escape/non-losing action exists | 2,844 | 10 | 6 |
| Existing attack certified by current private view, escape exists | 83 | 6 | 20 |
| Existing attack not currently certified, escape exists in truth | 47 | 41 | 42 |

These compare choices on the **same recorded states**, not new trajectories or
causal full-game results. The actor already does better than this head at escaping
visible danger. The failure therefore does not establish that the shared
representation is incapable of representing those tactics; the auxiliary fit,
its loss distribution, and its use of the features can also be responsible.
The current private actor remains unchanged. An override based on this head is
not supported. Hidden-threat reasoning remains a more consequential open question;
future learning or planning experiments need to separate that from visible tactics.

For example, in test game 80600426 at ply 11, Black's king on e8 was attacked by
the visible knight on d6. The recorded h6-h5 move lost immediately, but the head
assigned it only 2.43% danger. These replay details use referee truth only to audit
the already recorded action and certify what was visible.

Evidence: [action-level diagnosis](../results/selfplay-danger-head-failure-analysis-2026-11-11.json)
and [state-conditioned choices](../results/selfplay-danger-state-groups-2026-11-11.json).
